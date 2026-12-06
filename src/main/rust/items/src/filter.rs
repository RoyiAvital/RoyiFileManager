//! The Filter Bar on display names (Done/FilterFiles002.md).
//!
//! A `Program` is the text `fman.impl.filter_pattern.compile_filter` reads:
//! segments of fixed length, separated by `*`, each matched at the leftmost
//! position after the previous one, as Python's `re` matches their
//! regular-expression form with IGNORECASE. `Prefix` is the cursor rule,
//! `name.lower().startswith(prefix)`. python_table.rs reads both from Python
//! and runs them without the GIL.
//!
//! Case, as `re` compiles these atoms: with `fold` its simple lower-case map,
//! a class over ranges R matches `x` when `fold(x)` is in R, is the fold of a
//! member of R, or is an extra case of such a fold; a literal is the class of
//! one code point. A range reaching past U+FFFF also matches `x` when the
//! upper case of `fold(x)` is in it (re's RANGE_UNI_IGNORE). Verified against
//! `re` on every code point.
//!
//! Matching reports its work to a `Pace`, in code points and atom tests, which
//! can stop it inside a name: a newer keystroke need not wait for a long one.

use crate::keys::{final_sigma, lower_into};
use crate::segment::Text;
use crate::unicode::{LATIN1_LOWER, RE_EXTRA_CASES, RE_FOLD, RE_UPPER};

/// Matching was stopped by its `Pace`.
pub struct Stopped;

/// Told the work done while matching; an error stops the matching.
pub trait Pace {
    fn spend(&mut self, work: usize) -> Result<(), Stopped>;
}

/// One position of a segment.
pub enum Atom {
    /// A code point.
    Literal(u32),
    /// `?`: any code point except U+000A, as `re`'s `.`.
    Any,
    /// A bracket class: negated, and its inclusive ranges.
    Class(bool, Vec<(u32, u32)>),
}

/// A compiled Filter Bar text. The first segment is tried only at the start
/// when `anchored_start`, the last only at the end when `anchored_end`.
/// Without segments every name matches.
pub struct Program {
    pub negate: bool,
    pub anchored_start: bool,
    pub anchored_end: bool,
    pub segments: Vec<Vec<Atom>>,
}

/// re's fold of a code point (_sre.unicode_tolower).
#[inline]
fn fold(code: u32) -> u32 {
    match RE_FOLD.binary_search_by_key(&code, |&(source, _)| source) {
        Ok(index) => RE_FOLD[index].1,
        Err(_) => code,
    }
}

/// Whether `code` is in `ranges`: a class has a few, so a linear search is the fastest.
#[inline]
fn in_ranges(ranges: &[(u32, u32)], code: u32) -> bool {
    ranges.iter().any(|&(first, last)| first <= code && code <= last)
}

/// The union of `ranges`, sorted and disjoint.
fn merged(mut ranges: Vec<(u32, u32)>) -> Vec<(u32, u32)> {
    ranges.sort_unstable();
    let mut result: Vec<(u32, u32)> = Vec::with_capacity(ranges.len());
    for (first, last) in ranges {
        match result.last_mut() {
            Some(previous) if first <= previous.1.saturating_add(1) => previous.1 = previous.1.max(last),
            _ => result.push((first, last)),
        }
    }
    result
}

/// An atom ready to test code points: a table below 256, the rule above.
struct Test {
    latin1: [bool; 256],
    any: bool,
    negated: bool,
    ranges: Vec<(u32, u32)>,
    /// The other folds that match, sorted: the folds of the members that
    /// `fold` changes, the extra cases of the class's folds and, for a range
    /// reaching past U+FFFF, the folds whose upper case it holds (RE_UPPER).
    folds: Vec<u32>,
}

impl Test {
    fn new(atom: &Atom, latin1_folds: &[u32; 256]) -> Test {
        let (negated, ranges) = match atom {
            Atom::Any => {
                let mut latin1 = [true; 256];
                latin1[b'\n' as usize] = false;
                return Test { latin1, any: true, negated: false, ranges: Vec::new(), folds: Vec::new() };
            }
            Atom::Literal(code) => (false, vec![(*code, *code)]),
            Atom::Class(negated, ranges) => (*negated, ranges.clone()),
        };
        // re's upper-case rule for ranges reaching past U+FFFF (RE_UPPER, below).
        let reaching = ranges.iter().filter(|&&(_, last)| last > 0xFFFF).map(|&(first, _)| first).min();
        let ranges = merged(ranges);
        // Ranges stay ranges: only the members `fold` changes are listed.
        let mut folds = Vec::new();
        for &(first, last) in &ranges {
            let start = RE_FOLD.partition_point(|&(source, _)| source < first);
            folds.extend(RE_FOLD[start..].iter().take_while(|&&(source, _)| source <= last).map(|&(_, target)| target));
        }
        folds.sort_unstable();
        folds.dedup();
        let extras: Vec<u32> = RE_EXTRA_CASES.iter()
            .filter(|&&(key, _)| in_ranges(&ranges, key) || folds.binary_search(&key).is_ok())
            .map(|&(_, value)| value).collect();
        folds.extend(extras);
        // The upper cases in RE_UPPER are below U+10000, and a range reaching past U+FFFF
        // holds every code point from its first up: those from the lowest first up are in it.
        if let Some(lowest) = reaching {
            let start = RE_UPPER.partition_point(|&(upper, _)| upper < lowest);
            folds.extend(RE_UPPER[start..].iter().map(|&(_, target)| target));
        }
        folds.sort_unstable();
        folds.dedup();
        let mut test = Test { latin1: [false; 256], any: false, negated, ranges, folds };
        for (code, &folded) in latin1_folds.iter().enumerate() {
            test.latin1[code] = test.member(folded) != negated;
        }
        test
    }

    /// Whether a fold belongs to the class, before negation.
    #[inline]
    fn member(&self, folded: u32) -> bool {
        in_ranges(&self.ranges, folded) || self.folds.binary_search(&folded).is_ok()
    }

    #[inline]
    fn passes(&self, code: u32) -> bool {
        if code < 256 {
            self.latin1[code as usize]
        } else {
            self.any || self.member(fold(code)) != self.negated
        }
    }
}

/// A name's code points: Latin-1 bytes as they are stored, or decoded UTF-16.
trait Units {
    fn count(&self) -> usize;
    fn passes(&self, test: &Test, index: usize) -> bool;
    /// The first index in `from..=to` where `test` passes.
    fn scan(&self, test: &Test, from: usize, to: usize) -> Option<usize>;
}

impl Units for [u8] {
    #[inline]
    fn count(&self) -> usize {
        self.len()
    }
    #[inline]
    fn passes(&self, test: &Test, index: usize) -> bool {
        test.latin1[self[index] as usize]
    }
    #[inline]
    fn scan(&self, test: &Test, from: usize, to: usize) -> Option<usize> {
        self[from..=to].iter().position(|&byte| test.latin1[byte as usize]).map(|offset| from + offset)
    }
}

impl Units for [u32] {
    #[inline]
    fn count(&self) -> usize {
        self.len()
    }
    #[inline]
    fn passes(&self, test: &Test, index: usize) -> bool {
        test.passes(self[index])
    }
    #[inline]
    fn scan(&self, test: &Test, from: usize, to: usize) -> Option<usize> {
        self[from..=to].iter().position(|&code| test.passes(code)).map(|offset| from + offset)
    }
}

/// UTF-16LE to code points: pairs combined, lone surrogates kept, as in a Python str.
fn decode(bytes: &[u8], out: &mut Vec<u32>) {
    out.clear();
    let mut units = bytes.chunks_exact(2).map(|pair| u16::from_le_bytes([pair[0], pair[1]])).peekable();
    while let Some(unit) = units.next() {
        let mut code = unit as u32;
        if (0xD800..0xDC00).contains(&unit) {
            if let Some(low) = units.next_if(|low| (0xDC00..0xE000).contains(low)) {
                code = 0x10000 + ((code - 0xD800) << 10) + (low as u32 - 0xDC00);
            }
        }
        out.push(code);
    }
}

struct Segment {
    tests: Vec<Test>,
    /// The atom scanned for: the one that passes the fewest Latin-1 code points.
    anchor: usize,
}

/// Work a name may do before it tells its `Pace`, which can then stop it.
const CHUNK: usize = 4096;

impl Segment {
    /// The leftmost position in `lowest..=highest` where every atom passes:
    /// a scan for the anchor atom, then the others at each candidate. Adds its
    /// work to `work`, and tells `pace` once there is a CHUNK of it.
    fn find<U: Units + ?Sized>(&self, units: &U, lowest: usize, highest: usize, work: &mut usize, pace: &mut impl Pace)
        -> Result<Option<usize>, Stopped> {
        let anchor = &self.tests[self.anchor];
        let mut start = lowest;
        while start <= highest {
            let Some(found) = units.scan(anchor, start + self.anchor, highest + self.anchor) else {
                return Ok(None);
            };
            let position = found - self.anchor;
            *work += self.tests.len();
            if *work >= CHUNK {
                pace.spend(std::mem::take(work))?;
            }
            if self.tests.iter().enumerate().all(|(index, test)| index == self.anchor || units.passes(test, position + index)) {
                return Ok(Some(position));
            }
            start = position + 1;
        }
        Ok(None)
    }
}

/// A `Program`, compiled for one call.
pub struct Matcher {
    negate: bool,
    anchored_start: bool,
    anchored_end: bool,
    segments: Vec<Segment>,
    points: Vec<u32>,
}

impl Matcher {
    pub fn new(program: &Program) -> Matcher {
        let mut latin1_folds = [0u32; 256];
        for (code, folded) in latin1_folds.iter_mut().enumerate() {
            *folded = fold(code as u32);
        }
        let segments = program.segments.iter().map(|atoms| {
            let tests: Vec<Test> = atoms.iter().map(|atom| Test::new(atom, &latin1_folds)).collect();
            let anchor = (0..tests.len()).filter(|&index| !tests[index].any)
                .min_by_key(|&index| tests[index].latin1.iter().filter(|&&passes| passes).count()).unwrap_or(0);
            Segment { tests, anchor }
        }).collect();
        Matcher { negate: program.negate, anchored_start: program.anchored_start, anchored_end: program.anchored_end,
            segments, points: Vec::new() }
    }

    /// Whether `name` matches, and the work not yet told to `pace`: a long
    /// name tells it as it goes, so `pace` may stop it.
    pub fn matches(&mut self, name: Text<'_>, pace: &mut impl Pace) -> Result<(bool, usize), Stopped> {
        if self.segments.is_empty() {
            return Ok((!self.negate, 0));
        }
        match name {
            Text::Latin1(bytes) => self.run(bytes, pace),
            Text::Utf16(bytes) => {
                let mut points = std::mem::take(&mut self.points);
                decode(bytes, &mut points);
                let result = self.run(&points[..], pace);
                self.points = points;
                result
            }
        }
    }

    fn run<U: Units + ?Sized>(&self, units: &U, pace: &mut impl Pace) -> Result<(bool, usize), Stopped> {
        let mut work = units.count();
        let found = self.found(units, &mut work, pace)?;
        Ok((found != self.negate, work))
    }

    /// Whether every segment is found, each after the previous one.
    fn found<U: Units + ?Sized>(&self, units: &U, work: &mut usize, pace: &mut impl Pace) -> Result<bool, Stopped> {
        let count = units.count();
        let last = self.segments.len() - 1;
        let mut from = 0;
        for (index, segment) in self.segments.iter().enumerate() {
            let length = segment.tests.len();
            if count < length {
                return Ok(false);
            }
            let (mut lowest, mut highest) = (from, count - length);
            if index == 0 && self.anchored_start {
                highest = 0;
            }
            if index == last && self.anchored_end {
                lowest = lowest.max(count - length);
            }
            if lowest > highest {
                return Ok(false);
            }
            match segment.find(units, lowest, highest, work, pace)? {
                Some(position) => from = position + length,
                None => return Ok(false),
            }
        }
        Ok(true)
    }
}

/// The cursor rule: a display name whose `str.lower()` starts with a prefix
/// Python lowered. A name is lowered only as far as the prefix reaches.
pub struct Prefix {
    prefix: Vec<u32>,
    points: Vec<u32>,
    lowered: Vec<u32>,
}

impl Prefix {
    pub fn new(prefix: Vec<u32>) -> Prefix {
        Prefix { prefix, points: Vec::new(), lowered: Vec::new() }
    }

    pub fn matches(&mut self, name: Text<'_>) -> bool {
        let Prefix { prefix, points, lowered } = self;
        match name {
            // Every Latin-1 character lowers to one Latin-1 character.
            Text::Latin1(bytes) => prefix.len() <= bytes.len()
                && prefix.iter().zip(bytes).all(|(&wanted, &byte)| LATIN1_LOWER[byte as usize] as u32 == wanted),
            Text::Utf16(bytes) => {
                if prefix.is_empty() {
                    return true;
                }
                decode(bytes, points);
                let mut matched = 0;
                for index in 0..points.len() {
                    let code = points[index];
                    lowered.clear();
                    if code < 0x80 {
                        lowered.push(if (b'A' as u32..=b'Z' as u32).contains(&code) { code + 32 } else { code });
                    } else if code == 0x3A3 {
                        lowered.push(if final_sigma(points, index) { 0x3C2 } else { 0x3C3 });
                    } else {
                        lower_into(code, lowered);
                    }
                    // A prefix may end inside an expansion: İ lowers to i and U+0307.
                    for &code in lowered.iter() {
                        if code != prefix[matched] {
                            return false;
                        }
                        matched += 1;
                        if matched == prefix.len() {
                            return true;
                        }
                    }
                }
                false
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn stored(units: &[u16]) -> (Vec<u8>, bool) {
        if units.iter().all(|&unit| unit < 256) {
            (units.iter().map(|&unit| unit as u8).collect(), true)
        } else {
            (units.iter().flat_map(|unit| unit.to_le_bytes()).collect(), false)
        }
    }

    fn text(bytes: &(Vec<u8>, bool)) -> Text<'_> {
        if bytes.1 { Text::Latin1(&bytes.0) } else { Text::Utf16(&bytes.0) }
    }

    fn atoms(pattern: &str) -> Vec<Atom> {
        pattern.chars().map(|character| if character == '?' { Atom::Any } else { Atom::Literal(character as u32) })
            .collect()
    }

    fn program(negate: bool, anchored_start: bool, anchored_end: bool, segments: Vec<Vec<Atom>>) -> Matcher {
        Matcher::new(&Program { negate, anchored_start, anchored_end, segments })
    }

    struct Unlimited;

    impl Pace for Unlimited {
        fn spend(&mut self, _work: usize) -> Result<(), Stopped> {
            Ok(())
        }
    }

    fn hit(matcher: &mut Matcher, name: Text<'_>) -> bool {
        matches!(matcher.matches(name, &mut Unlimited), Ok((true, _)))
    }

    fn matches(matcher: &mut Matcher, name: &str) -> bool {
        let units: Vec<u16> = name.encode_utf16().collect();
        hit(matcher, text(&stored(&units)))
    }

    #[test]
    fn segments_anchors_and_negation() {
        let mut substring = program(false, false, false, vec![atoms("rep")]);
        assert!(matches(&mut substring, "Annual REPort.pdf") && !matches(&mut substring, "re"));
        let mut prefix = program(false, true, false, vec![atoms("rep")]);
        assert!(matches(&mut prefix, "Report") && !matches(&mut prefix, "a report"));
        let mut suffix = program(false, false, true, vec![atoms(".pdf")]);
        assert!(matches(&mut suffix, "a.PDF") && !matches(&mut suffix, "a.pdf.bak"));
        let mut whole = program(false, true, true, vec![atoms("ab")]);
        assert!(matches(&mut whole, "AB") && !matches(&mut whole, "abc") && !matches(&mut whole, "cab"));
        // `a*z`, each segment leftmost after the previous one; `?` is one code point.
        let mut ordered = program(false, true, true, vec![atoms("a"), atoms("?z")]);
        assert!(matches(&mut ordered, "abz") && matches(&mut ordered, "a\u{3A9}z") && !matches(&mut ordered, "az"));
        let mut negated = program(true, false, false, vec![atoms("tmp")]);
        assert!(matches(&mut negated, "report") && !matches(&mut negated, "backup.TMP"));
        // No segments (`*`, `^*$`): every name; negated (`!*`): none.
        assert!(matches(&mut program(false, true, true, vec![]), ""));
        assert!(!matches(&mut program(true, false, false, vec![]), "anything"));
        let mut many = program(false, false, false, (0..8).map(|_| atoms("?")).chain([atoms("?Z")]).collect());
        assert!(!matches(&mut many, &"a".repeat(255)) && matches(&mut many, "abcdefghiz"));
    }

    #[test]
    fn case_follows_re_ignorecase() {
        let literal = |code: u32| program(false, false, false, vec![vec![Atom::Literal(code)]]);
        for (pattern, accepted, rejected) in [
            ('i', &["I", "\u{130}", "\u{131}"][..], &["j"][..]),
            ('s', &["S", "\u{17F}"], &["\u{DF}"]),
            ('\u{3C3}', &["\u{3A3}", "\u{3C2}"], &["s"]),
            ('\u{B5}', &["\u{3BC}", "\u{39C}"], &["u"]),
            ('k', &["K", "\u{212A}"], &["l"]),
            ('\u{10400}', &["\u{10428}"], &["\u{10401}"]),
        ] {
            let mut matcher = literal(pattern as u32);
            for name in accepted {
                assert!(matches(&mut matcher, name), "{pattern:?} {name:?}");
            }
            for name in rejected {
                assert!(!matches(&mut matcher, name), "{pattern:?} {name:?}");
            }
        }
        let mut letters = program(false, false, false, vec![vec![Atom::Class(false, vec![('a' as u32, 'z' as u32)])]]);
        assert!(matches(&mut letters, "\u{212A}") && matches(&mut letters, "Q") && !matches(&mut letters, "\u{E9}"));
        let mut not_s = program(false, false, false, vec![vec![Atom::Class(true, vec![('s' as u32, 's' as u32)])]]);
        assert!(!matches(&mut not_s, "S") && !matches(&mut not_s, "\u{17F}") && matches(&mut not_s, "\n"));
        let mut everything = program(false, false, false,
            vec![vec![Atom::Class(false, vec![(0, 0x10FFFF)])]]);
        assert!(matches(&mut everything, "\u{10FFFF}") && matches(&mut everything, "\n"));
        let mut double = program(false, false, false, vec![atoms("ss")]);
        assert!(matches(&mut double, "SS") && !matches(&mut double, "\u{DF}"));
        let mut any = program(false, false, false, vec![atoms("?")]);
        for name in ["\r", "\u{85}", "\u{2028}", "\u{2029}", "\u{0}"] {
            assert!(matches(&mut any, name), "{name:?}");
        }
        assert!(!matches(&mut any, "\n"));
        // A range reaching past U+FFFF also matches by upper case: ŉ upper-cases to ʼN.
        let class = |negated: bool, ranges: Vec<(u32, u32)>| program(false, false, false, vec![vec![Atom::Class(negated, ranges)]]);
        assert!(matches(&mut class(false, vec![(0x2B0, 0x10000)]), "\u{149}"));
        assert!(!matches(&mut class(true, vec![(0x2B0, 0x10000)]), "\u{149}"));
        assert!(!matches(&mut class(false, vec![(0x2B0, 0xFFFF)]), "\u{149}"));
        // Ranges are merged: duplicates and overlaps change nothing.
        let mut merged = class(false, vec![(0x63, 0x66), (0x61, 0x64), (0x61, 0x64), (0x67, 0x67)]);
        assert!(matches(&mut merged, "G") && matches(&mut merged, "a") && !matches(&mut merged, "h"));
    }

    /// Stops after a budget of work.
    struct Budget(usize);

    impl Pace for Budget {
        fn spend(&mut self, work: usize) -> Result<(), Stopped> {
            self.0 = self.0.checked_sub(work).ok_or(Stopped)?;
            Ok(())
        }
    }

    #[test]
    fn a_pace_stops_matching_inside_a_name() {
        let name: Vec<u16> = "a".repeat(16_000).encode_utf16().chain([0x3A9]).collect();
        let mut matcher = program(false, false, false, vec![atoms(&("a".repeat(240) + "b"))]);
        // About 240 atom tests at each of 15,760 positions: stopped long before.
        assert!(matcher.matches(text(&stored(&name)), &mut Budget(100_000)).is_err());
        assert!(matches!(matcher.matches(text(&stored(&name)), &mut Unlimited), Ok((false, _))));
    }

    #[test]
    fn surrogates_and_nul() {
        let lone = |units: &[u16]| (units.iter().flat_map(|unit| unit.to_le_bytes()).collect::<Vec<u8>>(), false);
        let mut high = program(false, false, false, vec![vec![Atom::Literal(0xD800)]]);
        assert!(hit(&mut high, text(&lone(&[0x41, 0xD800]))));
        // A pair is one code point: U+10000 holds no lone U+D800.
        assert!(!hit(&mut high, text(&lone(&[0xD800, 0xDC00]))));
        let mut astral = program(false, true, true, vec![atoms("?")]);
        assert!(hit(&mut astral, text(&lone(&[0xD800, 0xDC00]))));
        let mut nul = program(false, false, false, vec![vec![Atom::Literal(0)]]);
        assert!(hit(&mut nul, Text::Latin1(b"a\0")) && !hit(&mut nul, Text::Latin1(b"a0")));
        // The same name stored as Latin-1 and as UTF-16 (another character makes it UTF-16).
        let mut report = program(false, false, false, vec![atoms("report")]);
        assert!(matches(&mut report, "Report") && matches(&mut report, "\u{3A9} Report"));
    }

    #[test]
    fn cursor_prefix_follows_str_lower() {
        let check = |prefix: &str, name: &str| {
            let units: Vec<u16> = name.encode_utf16().collect();
            Prefix::new(prefix.chars().map(|character| character as u32).collect()).matches(text(&stored(&units)))
        };
        assert!(check("rep", "REPORT") && check("", "x") && !check("REP", "REPORT") && !check("abc", "ab"));
        // İ lowers to i and U+0307: a prefix may end inside it.
        assert!(check("i", "\u{130}stanbul") && check("i\u{307}", "\u{130}stanbul") && check("i\u{307}s", "\u{130}stanbul"));
        assert!(!check("is", "\u{130}stanbul"));
        // Final sigma, also past a case-ignorable apostrophe.
        assert!(check("\u{3BF}\u{3B4}\u{3BF}\u{3C2}", "\u{39F}\u{394}\u{39F}\u{3A3}"));
        assert!(check("\u{3BF}\u{3B4}\u{3BF}\u{3C2} ", "\u{39F}\u{394}\u{39F}\u{3A3} \u{391}"));
        assert!(check("\u{3B1}\u{3C3}'", "\u{391}\u{3A3}'\u{392}") && check("a'\u{3C2}", "A'\u{3A3}"));
        assert!(!check("\u{3BF}\u{3B4}\u{3BF}\u{3C3}", "\u{39F}\u{394}\u{39F}\u{3A3}"));
        // An astral character is not its high surrogate.
        let mut lone = Prefix::new(vec![0xD800]);
        assert!(!lone.matches(Text::Utf16(&[0x00, 0xD8, 0x00, 0xDC])) && lone.matches(Text::Utf16(&[0x00, 0xD8, 0x41, 0x00])));
    }
}
