//! Tables and Python (Done/FSPaneArch003.md): `build` turns a Listing's
//! columns into a table, with the validation messages of `fman.listing`;
//! the other functions read a table: whole columns, single values, sorts,
//! filters, name lookups, equality and reconciliation. A child module of
//! python.rs, so it shares its declarations.
//!
//! Value rules: four value types (int, float, bool, str), each with None as
//! the missing value. Integers fit 64 bits and attributes 32. A date outside
//! 64-bit nanoseconds, or exactly -2**63 (the stored marker), reads back as
//! unknown: None for mtimes_ns, 0 for created_ns; an unknown creation time
//! never lets reconcile carry state. NaN is rejected. Texts hold at most
//! 32,767 UTF-16 units and survive UTF-16 unchanged: a surrogate pair written
//! as two code points is the same Windows name as the character it encodes, so
//! it is rejected. Names and labels hold no NUL.

use super::*;
use crate::filter::{Atom, Matcher, Pace, Prefix, Program, Stopped};
use crate::segment::{Text, Texts, MAX_UNITS, MISSING, SEG_SHIFT};
use crate::table::{has_duplicates, name_index, reconcile as reconciled, vector, Extra, Key, Touched};

/// The module constants that name fields; `EXTRA + i` is provider column `i`.
pub(super) const FIELDS: [(&CStr, c_long); 10] = [(c"NAMES", 0), (c"DISPLAY_NAMES", 1), (c"IS_DIR", 2),
    (c"SIZES", 3), (c"MTIMES_NS", 4), (c"ATTRIBUTES", 5), (c"CREATED_NS", 6), (c"IDENTITIES", 7), (c"LABELS", 8),
    (c"EXTRA", 16)];

#[derive(Clone, Copy)]
pub(super) enum Field {
    Names,
    DisplayNames,
    IsDir,
    Sizes,
    MtimesNs,
    Attributes,
    CreatedNs,
    Identities,
    Labels,
    Extra(usize),
}

/// The columns parse_batches returns, in its order.
pub(super) const SCAN_FIELDS: [Field; 7] = [Field::Names, Field::IsDir, Field::Sizes, Field::MtimesNs,
    Field::Attributes, Field::CreatedNs, Field::Identities];

unsafe fn field_of(code: *mut PyObject, table: &Table) -> Result<Field> {
    let mut overflow = 0;
    let code = unsafe { PyLong_AsLongLongAndOverflow(code, &mut overflow) };
    if code == -1 && unsafe { !PyErr_Occurred().is_null() } {
        return Err(Error::Python);
    }
    Ok(match code {
        0 => Field::Names,
        1 => Field::DisplayNames,
        2 => Field::IsDir,
        3 => Field::Sizes,
        4 => Field::MtimesNs,
        5 => Field::Attributes,
        6 => Field::CreatedNs,
        7 => Field::Identities,
        8 => Field::Labels,
        code if overflow == 0 && code >= 16 && ((code - 16) as usize) < table.extras.len() => Field::Extra((code - 16) as usize),
        _ => return Err(Error::Value(c"unknown field")),
    })
}

// ---- Python values to stored values ----

/// An exact int's value: None when `value` is not an int, Some(None) beyond 64 bits.
#[inline]
unsafe fn integer(value: *mut PyObject) -> Option<Option<i64>> {
    unsafe {
        if type_of(value) != globals().int_type {
            return None;
        }
        let mut overflow = 0;
        let result = PyLong_AsLongLongAndOverflow(value, &mut overflow);
        Some((overflow == 0).then_some(result))
    }
}

/// A str's stored text in `out`: Latin-1 when every code point is below 256,
/// else UTF-16LE with lone surrogates kept. None for a value that is not a
/// str, for a surrogate pair written as two code points, or above MAX_UNITS.
unsafe fn stored_text<'a>(value: *mut PyObject, points: &mut Vec<u32>, out: &'a mut Vec<u8>) -> Result<Option<Text<'a>>> {
    if unsafe { type_of(value) } != globals().str_type {
        return Ok(None);
    }
    // Each code point takes at least one UTF-16 unit: reject before copying.
    if unsafe { PyUnicode_GetLength(value) } as usize > MAX_UNITS {
        return Ok(None);
    }
    unsafe { code_points(value, points)? };
    out.clear();
    if points.iter().all(|&code| code < 256) {
        if points.len() > MAX_UNITS {
            return Ok(None);
        }
        out.extend(points.iter().map(|&code| code as u8));
        return Ok(Some(Text::Latin1(out)));
    }
    let mut high = false;
    for &code in points.iter() {
        if high && (0xDC00..0xE000).contains(&code) {
            return Ok(None);
        }
        high = (0xD800..0xDC00).contains(&code);
        if code >= 0x10000 {
            let value = code - 0x10000;
            out.extend_from_slice(&(0xD800 + (value >> 10) as u16).to_le_bytes());
            out.extend_from_slice(&(0xDC00 + (value & 0x3FF) as u16).to_le_bytes());
        } else {
            out.extend_from_slice(&(code as u16).to_le_bytes());
        }
    }
    if out.len() / 2 > MAX_UNITS {
        return Ok(None);
    }
    Ok(Some(Text::Utf16(out)))
}

/// A valid entry name's stored text: a text that is not empty, `.` or `..`
/// and holds no `/`, `\` or NUL.
unsafe fn stored_name<'a>(value: *mut PyObject, points: &mut Vec<u32>, out: &'a mut Vec<u8>) -> Result<Option<Text<'a>>> {
    let Some(text) = (unsafe { stored_text(value, points, out)? }) else { return Ok(None) };
    let valid = !points.is_empty() && points[..] != [b'.' as u32] && points[..] != [b'.' as u32, b'.' as u32]
        && !points.iter().any(|&code| code == b'/' as u32 || code == b'\\' as u32 || code == 0);
    Ok(valid.then_some(text))
}

/// A provider column: one type for every value that is not None.
unsafe fn extra_column(values: *mut PyObject, total: usize, slices: &mut Slices) -> Result<Extra> {
    let invalid = || Error::Value(c"Invalid provider column");
    let globals = globals();
    unsafe {
        let item = |entry: usize| PyTuple_GetItem(values, entry as Py_ssize_t);
        let Some(kind) = (0..total).map(item).find(|&value| value != globals.none).map(|value| type_of(value)) else {
            return Ok(Extra::Missing);
        };
        if kind == globals.int_type {
            let mut column = vector(total)?;
            for entry in 0..total {
                let value = item(entry);
                column.push(if value == globals.none { None } else {
                    Some(integer(value).flatten().ok_or_else(invalid)?)
                });
                slices.tick(1);
            }
            Ok(Extra::Int(column))
        } else if kind == globals.float_type {
            let mut column = vector(total)?;
            for entry in 0..total {
                let value = item(entry);
                column.push(if value == globals.none { None } else {
                    let number = if type_of(value) == kind { PyFloat_AsDouble(value) } else { f64::NAN };
                    Some(number).filter(|number| !number.is_nan()).ok_or_else(invalid)?.into()
                });
                slices.tick(1);
            }
            Ok(Extra::Float(column))
        } else if kind == type_of(globals.true_) {
            let mut column = vector(total)?;
            for entry in 0..total {
                let value = item(entry);
                column.push(if value == globals.none { None } else if value == globals.true_ { Some(true) }
                    else if value == globals.false_ { Some(false) } else { return Err(invalid()) });
                slices.tick(1);
            }
            Ok(Extra::Bool(column))
        } else if kind == globals.str_type {
            let (mut texts, mut missing) = (Texts::with_capacity(total, total * 16)?, vector(total)?);
            let (mut points, mut encoded) = (Vec::new(), Vec::new());
            for entry in 0..total {
                let value = item(entry);
                if value == globals.none {
                    texts.push(Text::Latin1(&[]))?;
                    missing.push(true);
                    slices.tick(1);
                } else {
                    texts.push(stored_text(value, &mut points, &mut encoded)?.ok_or_else(invalid)?)?;
                    missing.push(false);
                    slices.tick(1 + points.len());
                }
            }
            Ok(Extra::Text(texts, missing))
        } else {
            Err(invalid())
        }
    }
}

/// build(names, is_dir, sizes, mtimes_ns, attributes, created_ns, identities,
/// labels, extras) -> table. `extras` holds the value sequences of the
/// provider columns; the caller checks their keys. Checks run in the order
/// of `fman.listing.Listing`, so a listing with several faults reports the
/// same one.
pub(super) unsafe extern "C" fn build(_module: *mut PyObject, args: *const *mut PyObject, count: Py_ssize_t)
    -> *mut PyObject {
    boundary(|| unsafe { build_table(args, count) })
}

unsafe fn build_table(args: *const *mut PyObject, count: Py_ssize_t) -> Result<*mut PyObject> {
    let [names, flags, sizes, mtimes, attributes, created, identities, labels, extras] =
        *arguments::<9>(args, count, c"build() takes 9 arguments")?;
    let globals = globals();
    unsafe {
        let names = sequence(names)?;
        let columns = [sequence(flags)?, sequence(sizes)?, sequence(mtimes)?, sequence(attributes)?, sequence(created)?];
        let total = PyTuple_Size(names.0) as usize;
        if columns.iter().any(|column| PyTuple_Size(column.0) as usize != total) {
            return Err(Error::Value(c"Listing column lengths differ"));
        }
        let [flags, sizes, mtimes, attributes, created] = columns.each_ref().map(|column| column.0);
        let mut segments = Vec::new();
        for start in (0..total).step_by(SEG) {
            let entries = (total - start).min(SEG);
            segments.push(Segment::with_capacity(entries, entries * 16)?);
        }
        let item = |column: *mut PyObject, entry: usize| PyTuple_GetItem(column, entry as Py_ssize_t);
        let mut slices = Slices::new();
        let (mut points, mut encoded) = (Vec::new(), Vec::new());
        for entry in 0..total {
            let text = stored_name(item(names.0, entry), &mut points, &mut encoded)?
                .ok_or(Error::Value(c"Invalid directory entry name"))?;
            segments[entry >> SEG_SHIFT].names.push(text)?;
            slices.tick(1 + points.len());
        }
        let index = {
            let _released = Released::new();
            let index = name_index(&segments)?;
            (!has_duplicates(&segments, &index)).then_some(index)
        };
        let index = index.ok_or(Error::Value(c"Duplicate directory entry name"))?;
        for entry in 0..total {
            let flag = item(flags, entry);
            let flag = if flag == globals.true_ { 1 } else if flag == globals.false_ { 0 } else {
                return Err(Error::Value(c"Invalid directory flag"));
            };
            segments[entry >> SEG_SHIFT].is_dir.push(flag);
            slices.tick(1);
        }
        let mut negative = false;
        for entry in 0..total {
            let value = item(sizes, entry);
            let size = if value == globals.none { MISSING } else {
                let size = integer(value).flatten().ok_or(Error::Value(c"Invalid numeric listing column: sizes"))?;
                negative |= size < 0;
                size
            };
            segments[entry >> SEG_SHIFT].sizes.push(size);
            slices.tick(1);
        }
        for entry in 0..total {
            let value = item(mtimes, entry);
            let modified = if value == globals.none { MISSING } else {
                match integer(value) {
                    Some(modified) => modified.unwrap_or(MISSING),
                    None => return Err(Error::Value(c"Invalid numeric listing column: mtimes_ns")),
                }
            };
            segments[entry >> SEG_SHIFT].modified.push(modified);
            slices.tick(1);
        }
        for entry in 0..total {
            let value = integer(item(attributes, entry)).flatten().and_then(|value| u32::try_from(value).ok())
                .ok_or(Error::Value(c"Invalid numeric listing column: attributes"))?;
            segments[entry >> SEG_SHIFT].attributes.push(value);
            slices.tick(1);
        }
        for entry in 0..total {
            let value = integer(item(created, entry)).ok_or(Error::Value(c"Invalid numeric listing column: created_ns"))?;
            segments[entry >> SEG_SHIFT].created.push(value.unwrap_or(MISSING));
            slices.tick(1);
        }
        if negative {
            return Err(Error::Value(c"Negative file size"));
        }
        let mut data: *mut c_char = null_mut();
        let mut length: Py_ssize_t = 0;
        if type_of(identities) != globals.bytes_type || PyBytes_AsStringAndSize(identities, &mut data, &mut length) != 0
            || length as usize != total * 16 {
            return Err(Error::Value(c"Expected packed 128-bit identities"));
        }
        let data = std::slice::from_raw_parts(data.cast::<u8>(), length as usize);
        for (segment, chunk) in segments.iter_mut().zip(data.chunks(SEG * 16)) {
            segment.identities.extend(chunk.chunks_exact(16).map(|identity| <[u8; 16]>::try_from(identity).unwrap()));
        }
        let labels = if labels == globals.none { None } else {
            let labels = sequence(labels)?;
            let invalid = || Error::Value(c"Invalid display labels");
            if PyTuple_Size(labels.0) as usize != total {
                return Err(invalid());
            }
            let mut texts = Texts::with_capacity(total, total * 16)?;
            for entry in 0..total {
                let label = stored_text(item(labels.0, entry), &mut points, &mut encoded)?
                    .filter(|_| !points.contains(&0)).ok_or_else(invalid)?;
                texts.push(label)?;
                slices.tick(1 + points.len());
            }
            Some(texts)
        };
        let extras = sequence(extras)?;
        let mut provided = Vec::new();
        for position in 0..PyTuple_Size(extras.0) {
            let values = sequence(PyTuple_GetItem(extras.0, position))?;
            if PyTuple_Size(values.0) as usize != total {
                return Err(Error::Value(c"Invalid provider column"));
            }
            provided.push(extra_column(values.0, total, &mut slices)?);
        }
        let segments: Vec<Arc<Segment>> = segments.into_iter().map(Arc::new).collect();
        let table = {
            let _released = Released::new();
            let ordered = name_order(&segments, labels.as_ref())?;
            let table = Table::new(segments, None, ordered, labels, provided);
            let _ = table.index.set(index);
            table
        };
        table_capsule(Arc::new(table))
    }
}

// ---- Stored values to Python values ----

/// One reused object while a column's int repeats (equal sizes or times are
/// common); ints are immutable, so sharing is invisible.
#[derive(Default)]
struct Last {
    value: i64,
    object: Option<*mut PyObject>,
}

impl Last {
    #[inline]
    unsafe fn int(&mut self, value: i64) -> Result<*mut PyObject> {
        unsafe {
            if let Some(object) = self.object.filter(|_| self.value == value) {
                Py_IncRef(object);
                return Ok(object);
            }
            let created = object(PyLong_FromLongLong(value))?;
            self.value = value;
            self.object = Some(created);
            Ok(created)
        }
    }

    #[inline]
    unsafe fn known(&mut self, value: i64) -> Result<*mut PyObject> {
        if value == MISSING { Ok(unsafe { new_none() }) } else { unsafe { self.int(value) } }
    }
}

unsafe fn text_object(text: Text<'_>) -> Result<*mut PyObject> {
    unsafe {
        object(match text {
            Text::Latin1(bytes) => PyUnicode_DecodeLatin1(bytes.as_ptr().cast(), bytes.len() as Py_ssize_t, null_mut()),
            Text::Utf16(bytes) => {
                let mut order: c_int = -1;
                PyUnicode_DecodeUTF16(bytes.as_ptr().cast(), bytes.len() as Py_ssize_t, c"surrogatepass".as_ptr(),
                    &mut order)
            }
        })
    }
}

/// A new reference to entry `entry`'s value of `field`.
unsafe fn value(table: &Table, field: Field, entry: usize, last: &mut Last) -> Result<*mut PyObject> {
    let (segment, local) = table.segment(entry);
    let none = || -> Result<*mut PyObject> { Ok(unsafe { new_none() }) };
    unsafe {
        match field {
            Field::Names => text_object(segment.name(local)),
            Field::DisplayNames => text_object(table.display_name(entry)),
            Field::Labels => match &table.labels {
                Some(labels) => text_object(labels.get(entry)),
                None => none(),
            },
            Field::IsDir => object(PyBool_FromLong(segment.is_dir[local] as c_long)),
            Field::Sizes => last.known(segment.sizes[local]),
            Field::MtimesNs => last.known(segment.modified[local]),
            Field::Attributes => last.int(segment.attributes[local] as i64),
            Field::CreatedNs => last.int(Some(segment.created[local]).filter(|&created| created != MISSING).unwrap_or(0)),
            Field::Identities => object(PyBytes_FromStringAndSize(segment.identities[local].as_ptr().cast(), 16)),
            Field::Extra(index) => match &table.extras[index] {
                Extra::Missing => none(),
                Extra::Int(values) => values[entry].map_or_else(none, |value| last.int(value)),
                Extra::Float(values) => values[entry].map_or_else(none, |value| object(PyFloat_FromDouble(value))),
                Extra::Bool(values) => values[entry].map_or_else(none, |value| object(PyBool_FromLong(value as c_long))),
                Extra::Text(texts, missing) => if missing[entry] { none() } else { text_object(texts.get(entry)) },
            },
        }
    }
}

/// A whole column as Python objects: a tuple, bytes for the identities, None
/// for labels a table does not have. The GIL is handed over between slices.
/// The tuple holds only atomic values, so it is never in a cycle: untracked,
/// as the collector would leave it after visiting every item once.
pub(super) unsafe fn column_object(table: &Table, field: Field) -> Result<*mut PyObject> {
    unsafe {
        match field {
            Field::Labels if table.labels.is_none() => return Ok(new_none()),
            Field::Identities => {
                let result = Owned::new(PyBytes_FromStringAndSize(std::ptr::null(), (table.count * 16) as Py_ssize_t))?;
                let mut target = PyBytes_AsString(result.0).cast::<u8>();
                for segment in &table.segments {
                    let length = segment.identities.len() * 16;
                    std::ptr::copy_nonoverlapping(segment.identities.as_ptr().cast::<u8>(), target, length);
                    target = target.add(length);
                }
                return Ok(result.into_raw());
            }
            _ => {}
        }
        let tuple = Owned::new(PyTuple_New(table.count as Py_ssize_t))?;
        PyObject_GC_UnTrack(tuple.0.cast());
        let (mut last, mut slices) = (Last::default(), Slices::new());
        for entry in 0..table.count {
            PyTuple_SetItem(tuple.0, entry as Py_ssize_t, value(table, field, entry, &mut last)?);
            slices.tick(1 + text_units(table, field, entry));
        }
        Ok(tuple.into_raw())
    }
}

/// The length of entry `entry`'s text in `field`, 0 for other fields.
fn text_units(table: &Table, field: Field, entry: usize) -> usize {
    match field {
        Field::Names => table.name(entry).units(),
        Field::DisplayNames => table.display_name(entry).units(),
        Field::Labels => table.labels.as_ref().map_or(0, |labels| labels.get(entry).units()),
        Field::Extra(index) => match &table.extras[index] {
            Extra::Text(texts, _) => texts.get(entry).units(),
            _ => 0,
        },
        _ => 0,
    }
}

// ---- Module functions ----

/// count(table) -> int
pub(super) unsafe extern "C" fn count(_module: *mut PyObject, args: *const *mut PyObject, count: Py_ssize_t)
    -> *mut PyObject {
    boundary(|| unsafe {
        let [table] = *arguments::<1>(args, count, c"count() takes 1 argument")?;
        object(PyLong_FromUnsignedLongLong(table_of(table)?.count as u64))
    })
}

/// column(table, field) -> tuple, or bytes (IDENTITIES), or None (LABELS of a table without labels)
pub(super) unsafe extern "C" fn column(_module: *mut PyObject, args: *const *mut PyObject, count: Py_ssize_t)
    -> *mut PyObject {
    boundary(|| unsafe {
        let [table, field] = *arguments::<2>(args, count, c"column() takes 2 arguments")?;
        let table = table_of(table)?;
        column_object(table, field_of(field, table)?)
    })
}

/// get(table, field, index) -> one value of the field
pub(super) unsafe extern "C" fn get(_module: *mut PyObject, args: *const *mut PyObject, count: Py_ssize_t)
    -> *mut PyObject {
    boundary(|| unsafe {
        let [table, field, index] = *arguments::<3>(args, count, c"get() takes 3 arguments")?;
        let table = table_of(table)?;
        let field = field_of(field, table)?;
        let entry = match integer(index) {
            Some(Some(entry)) if (0..table.count as i64).contains(&entry) => entry as usize,
            Some(_) => return Err(Error::Index(c"entry index out of range")),
            None => return Err(Error::Type(c"entry indices must be int")),
        };
        value(table, field, entry, &mut Last::default())
    })
}

/// Entries of a uint32 buffer, each below the table's count.
unsafe fn entries_of(order: *mut PyObject, table: &Table) -> Result<Vec<u32>> {
    unsafe {
        let mut view: Py_buffer = std::mem::zeroed();
        if PyObject_GetBuffer(order, &mut view, 0) != 0 {
            return Err(Error::Python);
        }
        let result = (|| {
            if view.len % 4 != 0 {
                return Err(Error::Value(c"order must be a buffer of uint32 values"));
            }
            // An exporter may leave `buf` null for an empty buffer; a slice needs a pointer.
            let bytes = if view.len == 0 { &[][..] } else {
                std::slice::from_raw_parts(view.buf.cast::<u8>(), view.len as usize)
            };
            let mut entries = vector(bytes.len() / 4)?;
            for chunk in bytes.chunks_exact(4) {
                let entry = u32::from_ne_bytes(chunk.try_into().unwrap());
                if entry as usize >= table.count {
                    return Err(Error::Value(c"order entry out of range"));
                }
                entries.push(entry);
            }
            Ok(entries)
        })();
        PyBuffer_Release(&mut view);
        result
    }
}

/// The folder sizes Size passes: {entry: bytes or None}.
unsafe fn overlay_of(overlay: *mut PyObject, table: &Table) -> Result<Vec<(u32, Option<i64>)>> {
    let globals = globals();
    let invalid = || Error::Value(c"overlay must map entry indices to sizes or None");
    let mut result = Vec::new();
    unsafe {
        if overlay == globals.none {
            return Ok(result);
        }
        if type_of(overlay) != globals.dict_type {
            return Err(invalid());
        }
        let (mut position, mut key, mut value): (Py_ssize_t, *mut PyObject, *mut PyObject) = (0, null_mut(), null_mut());
        while PyDict_Next(overlay, &mut position, &mut key, &mut value) != 0 {
            let entry = integer(key).flatten().filter(|&entry| (0..table.count as i64).contains(&entry))
                .ok_or_else(invalid)?;
            let size = if value == globals.none { None } else { Some(integer(value).flatten().ok_or_else(invalid)?) };
            result.try_reserve(1).map_err(|_| Error::Failure(Failure::Memory))?;
            result.push((entry as u32, size));
        }
    }
    Ok(result)
}

/// sort(table, field, ascending, overlay) -> bytes of uint32 entry indices.
/// NAMES or DISPLAY_NAMES sort by the display name. For SIZES, folders sort by
/// `overlay` ({entry: bytes or None}, or None), files by their size.
pub(super) unsafe extern "C" fn sort(_module: *mut PyObject, args: *const *mut PyObject, count: Py_ssize_t)
    -> *mut PyObject {
    boundary(|| unsafe {
        let [table, field, ascending, overlay] = *arguments::<4>(args, count, c"sort() takes 4 arguments")?;
        let table = table_of(table)?.clone();
        let key = match field_of(field, &table)? {
            Field::Names | Field::DisplayNames => Key::Name,
            Field::Sizes => Key::Size,
            Field::MtimesNs => Key::Modified,
            Field::Extra(index) => Key::Extra(index),
            _ => return Err(Error::Value(c"cannot sort by this field")),
        };
        let ascending = truth(ascending)?;
        let overlay = overlay_of(overlay, &table)?;
        let order = {
            let _released = Released::new();
            table.sort(key, ascending, &overlay)
        }?;
        bytes_of_u32(&order)
    })
}

/// A filter spec from Python: `(field, operator, operand)`.
enum Spec {
    /// (ATTRIBUTES, 'none_of', mask): the hidden-file filter.
    NoneOf(u32),
    /// (DISPLAY_NAMES, 'pattern', program): the Filter Bar (filter.rs).
    Pattern(Program),
    /// (DISPLAY_NAMES, 'lower_prefix', prefix): the cursor rule (filter.rs).
    LowerPrefix(Vec<u32>),
}

/// The most atoms and class ranges in a program: the Filter Bar reads at most
/// 255 code points, so a larger program is not one of its own.
const MAX_ATOMS: usize = 4096;
/// Work (code points and atom tests) between two reads of the clock.
const SWEEP: usize = 64 * 1024;

unsafe fn spec_of(spec: *mut PyObject, table: &Table) -> Result<Spec> {
    unsafe {
        let spec = sequence(spec)?;
        let unsupported = || Error::Value(c"unsupported filter");
        if PyTuple_Size(spec.0) != 3 {
            return Err(unsupported());
        }
        let field = field_of(PyTuple_GetItem(spec.0, 0), table)?;
        let mut length: Py_ssize_t = 0;
        let operator = PyUnicode_AsUTF8AndSize(PyTuple_GetItem(spec.0, 1), &mut length);
        if operator.is_null() {
            return Err(Error::Python);
        }
        let operand = PyTuple_GetItem(spec.0, 2);
        match (field, std::slice::from_raw_parts(operator.cast::<u8>(), length as usize)) {
            (Field::Attributes, b"none_of") => Ok(Spec::NoneOf(integer(operand).flatten()
                .and_then(|mask| u32::try_from(mask).ok()).ok_or_else(unsupported)?)),
            (Field::DisplayNames, b"pattern") => Ok(Spec::Pattern(program_of(operand)?)),
            (Field::DisplayNames, b"lower_prefix") if type_of(operand) == globals().str_type => {
                let mut prefix = Vec::new();
                code_points(operand, &mut prefix)?;
                Ok(Spec::LowerPrefix(prefix))
            }
            _ => Err(unsupported()),
        }
    }
}

/// A code point from an exact int.
fn code_point(value: Option<Option<i64>>) -> Option<u32> {
    value.flatten().filter(|&code| (0..=0x10FFFF).contains(&code)).map(|code| code as u32)
}

/// `FilterMatcher.program`: (negate, anchored_start, anchored_end, segments).
/// A segment is a tuple of atoms: a code point, None (`?`) or (negated,
/// ((first, last), ...)).
unsafe fn program_of(value: *mut PyObject) -> Result<Program> {
    unsafe {
        let unsupported = || Error::Value(c"unsupported filter");
        let program = sequence(value)?;
        if PyTuple_Size(program.0) != 4 {
            return Err(unsupported());
        }
        let flags = [truth(PyTuple_GetItem(program.0, 0))?, truth(PyTuple_GetItem(program.0, 1))?,
            truth(PyTuple_GetItem(program.0, 2))?];
        let segments = sequence(PyTuple_GetItem(program.0, 3))?;
        let (mut result, mut total) = (Vec::new(), 0);
        for index in 0..PyTuple_Size(segments.0) {
            let atoms = sequence(PyTuple_GetItem(segments.0, index))?;
            let count = PyTuple_Size(atoms.0) as usize;
            total += count;
            if count == 0 || total > MAX_ATOMS {
                return Err(unsupported());
            }
            let mut segment = Vec::with_capacity(count);
            for position in 0..count {
                segment.push(atom_of(PyTuple_GetItem(atoms.0, position as Py_ssize_t), &mut total)?);
            }
            result.push(segment);
        }
        Ok(Program { negate: flags[0], anchored_start: flags[1], anchored_end: flags[2], segments: result })
    }
}

/// One atom; a class adds its ranges to `total`, the program's atoms and ranges.
unsafe fn atom_of(value: *mut PyObject, total: &mut usize) -> Result<Atom> {
    unsafe {
        let unsupported = || Error::Value(c"unsupported filter");
        if value == globals().none {
            return Ok(Atom::Any);
        }
        if let Some(code) = integer(value) {
            return code_point(Some(code)).map(Atom::Literal).ok_or_else(unsupported);
        }
        let class = sequence(value)?;
        if PyTuple_Size(class.0) != 2 {
            return Err(unsupported());
        }
        let negated = truth(PyTuple_GetItem(class.0, 0))?;
        let members = sequence(PyTuple_GetItem(class.0, 1))?;
        let count = PyTuple_Size(members.0) as usize;
        *total += count;
        if count == 0 || *total > MAX_ATOMS {
            return Err(unsupported());
        }
        let mut ranges = Vec::with_capacity(count);
        for index in 0..count {
            let pair = sequence(PyTuple_GetItem(members.0, index as Py_ssize_t))?;
            if PyTuple_Size(pair.0) != 2 {
                return Err(unsupported());
            }
            let first = code_point(integer(PyTuple_GetItem(pair.0, 0))).ok_or_else(unsupported)?;
            let last = code_point(integer(PyTuple_GetItem(pair.0, 1))).ok_or_else(unsupported)?;
            if first > last {
                return Err(unsupported());
            }
            ranges.push((first, last));
        }
        Ok(Atom::Class(negated, ranges))
    }
}

/// An optional `check` argument: None, or a callable.
unsafe fn check_of(value: Option<*mut PyObject>) -> Result<Option<*mut PyObject>> {
    match value {
        Some(check) if check != globals().none => {
            if unsafe { PyCallable_Check(check) } == 0 {
                return Err(Error::Type(c"check must be callable"));
            }
            Ok(Some(check))
        }
        _ => Ok(None),
    }
}

/// Paces a sweep without the GIL: about every WAKE of work, the GIL is taken
/// back to call `check`, whose exception stops the sweep, also inside a name.
struct Pacer {
    check: Option<*mut PyObject>,
    released: Option<Released>,
    work: usize,
    since: Instant,
    error: Option<Error>,
}

impl Pace for Pacer {
    #[inline]
    fn spend(&mut self, work: usize) -> std::result::Result<(), Stopped> {
        self.work += work;
        if self.work < SWEEP {
            return Ok(());
        }
        self.work = 0;
        if let Some(check) = self.check.filter(|_| self.since.elapsed() >= WAKE) {
            drop(self.released.take());
            if let Err(error) = unsafe { call_check(check) } {
                // Ends with the GIL held, as the sweep returns.
                self.error = Some(error);
                return Err(Stopped);
            }
            self.released = Some(Released::new());
            self.since = Instant::now();
        }
        Ok(())
    }
}

/// Tests `entries` with the GIL released, up to `limit` passing ones: `test`
/// tells whether an entry passes and the work it did not tell the pacer
/// itself. The passing entries, or their positions in `entries`.
unsafe fn sweep(entries: &[u32], positions: bool, limit: usize, check: Option<*mut PyObject>,
    mut test: impl FnMut(u32, &mut Pacer) -> std::result::Result<(bool, usize), Stopped>) -> Result<Vec<u32>> {
    let mut kept = vector(entries.len().min(limit))?;
    let mut pacer = Pacer { check, released: Some(Released::new()), work: 0, since: Instant::now(), error: None };
    for (position, &entry) in entries.iter().enumerate() {
        let Ok((passes, work)) = test(entry, &mut pacer) else { break };
        if passes {
            kept.push(if positions { position as u32 } else { entry });
            if kept.len() == limit {
                break;
            }
        }
        if pacer.spend(1 + work).is_err() {
            break;
        }
    }
    drop(pacer.released.take());
    pacer.error.map_or(Ok(kept), Err)
}

/// filter(table, order, spec[, check[, positions]]) -> bytes of uint32: the
/// entries of `order` (a uint32 buffer) that pass, in that order; with
/// `positions`, their positions in `order`. Specs: (ATTRIBUTES, 'none_of',
/// mask) and (DISPLAY_NAMES, 'pattern', program). Entries are tested with the
/// GIL released; `check` runs about every WAKE.
pub(super) unsafe extern "C" fn filter(_module: *mut PyObject, args: *const *mut PyObject, count: Py_ssize_t)
    -> *mut PyObject {
    boundary(|| unsafe {
        if !(3..=5).contains(&count) {
            return Err(Error::Type(c"filter() takes 3 to 5 arguments"));
        }
        let args = std::slice::from_raw_parts(args, count as usize);
        let table = table_of(args[0])?;
        let spec = spec_of(args[2], table)?;
        let check = check_of(args.get(3).copied())?;
        let positions = match args.get(4) {
            Some(&value) => truth(value)?,
            None => false,
        };
        let entries = entries_of(args[1], table)?;
        let table = table.clone();
        let kept = match spec {
            Spec::NoneOf(mask) => sweep(&entries, positions, usize::MAX, check,
                |entry, _| Ok((table.attributes(entry as usize) & mask == 0, 0)))?,
            Spec::Pattern(program) => {
                let mut matcher = {
                    let _released = Released::new();
                    Matcher::new(&program)
                };
                sweep(&entries, positions, usize::MAX, check,
                    |entry, pacer| matcher.matches(table.display_name(entry as usize), pacer))?
            }
            Spec::LowerPrefix(_) => return Err(Error::Value(c"unsupported filter")),
        };
        bytes_of_u32(&kept)
    })
}

/// first(table, order, spec[, check]) -> the position in `order` of the first
/// entry that passes, or -1. Spec: (DISPLAY_NAMES, 'lower_prefix', prefix),
/// the cursor rule. As `filter`, without the GIL.
pub(super) unsafe extern "C" fn first(_module: *mut PyObject, args: *const *mut PyObject, count: Py_ssize_t)
    -> *mut PyObject {
    boundary(|| unsafe {
        if !(3..=4).contains(&count) {
            return Err(Error::Type(c"first() takes 3 or 4 arguments"));
        }
        let args = std::slice::from_raw_parts(args, count as usize);
        let table = table_of(args[0])?;
        let Spec::LowerPrefix(prefix) = spec_of(args[2], table)? else {
            return Err(Error::Value(c"unsupported filter"));
        };
        let check = check_of(args.get(3).copied())?;
        let entries = entries_of(args[1], table)?;
        let table = table.clone();
        let mut prefix = Prefix::new(prefix);
        let found = sweep(&entries, true, 1, check, |entry, _| {
            let name = table.display_name(entry as usize);
            Ok((prefix.matches(name), name.units()))
        })?;
        object(PyLong_FromLongLong(found.first().map_or(-1, |&position| position as i64)))
    })
}

/// folders(table) -> bytes of uint32 entry indices: the folders, in Name order.
pub(super) unsafe extern "C" fn folders(_module: *mut PyObject, args: *const *mut PyObject, count: Py_ssize_t)
    -> *mut PyObject {
    boundary(|| unsafe {
        let [table] = *arguments::<1>(args, count, c"folders() takes 1 argument")?;
        let ordered = &table_of(table)?.ordered;
        bytes_of_u32(&ordered.order[..ordered.directories])
    })
}

/// find(table, name) -> the entry named `name`, or -1.
pub(super) unsafe extern "C" fn find(_module: *mut PyObject, args: *const *mut PyObject, count: Py_ssize_t)
    -> *mut PyObject {
    boundary(|| unsafe {
        let [table, name] = *arguments::<2>(args, count, c"find() takes 2 arguments")?;
        let table = table_of(table)?.clone();
        let (mut points, mut encoded) = (Vec::new(), Vec::new());
        let entry = match stored_text(name, &mut points, &mut encoded)? {
            Some(text) => {
                let _released = Released::new();
                table.find(text)?.map_or(-1, |entry| entry as i64)
            }
            None => -1,
        };
        object(PyLong_FromLongLong(entry))
    })
}

/// equal(table, other) -> bool: the same entries, labels and extras.
pub(super) unsafe extern "C" fn equal(_module: *mut PyObject, args: *const *mut PyObject, count: Py_ssize_t)
    -> *mut PyObject {
    boundary(|| unsafe {
        let [first, second] = *arguments::<2>(args, count, c"equal() takes 2 arguments")?;
        let (first, second) = (table_of(first)?.clone(), table_of(second)?.clone());
        let same = {
            let _released = Released::new();
            Arc::ptr_eq(&first, &second) || first.same(&second)
        };
        object(PyBool_FromLong(same as c_long))
    })
}

/// reconcile(previous, current[, touched]) -> {old entry: new entry} | None:
/// the pairs that may carry marks and the cursor across a refresh, None when
/// every entry keeps its index (`fman.listing.reconcile`). `touched`: None, or
/// a sequence of names that turns on pairing by name; a name no table could
/// hold turns it off again, the safe side. The names are read only when an
/// entry of `previous` lacks a verifiable identity; under the GIL they are
/// only copied, in time slices, and hashed without it.
pub(super) unsafe extern "C" fn reconcile(_module: *mut PyObject, args: *const *mut PyObject, count: Py_ssize_t)
    -> *mut PyObject {
    boundary(|| unsafe {
        if count != 2 && count != 3 {
            return Err(Error::Type(c"reconcile() takes 2 or 3 arguments"));
        }
        let args = std::slice::from_raw_parts(args, count as usize);
        let (previous, current) = (table_of(args[0])?.clone(), table_of(args[1])?.clone());
        let names = match args.get(2) {
            Some(&names) if names != globals().none => {
                let names = sequence(names)?;
                let weak = PyTuple_Size(names.0) == 0 || {
                    let _released = Released::new();
                    previous.has_unverifiable()
                };
                if weak { touched_texts(&names)? } else { None }
            }
            _ => None,
        };
        let pairs = {
            let _released = Released::new();
            let touched = match &names {
                Some((bytes, spans)) => Some(touched_of(bytes, spans)?),
                None => None,
            };
            reconciled(&previous, &current, touched.as_ref())
        }?;
        let Some(pairs) = pairs else { return Ok(new_none()) };
        let result = Owned::new(PyDict_New())?;
        let mut slices = Slices::new();
        for &(old, new) in &pairs {
            let key = Owned::new(PyLong_FromLongLong(old as i64))?;
            let value = Owned::new(PyLong_FromLongLong(new as i64))?;
            if PyDict_SetItem(result.0, key.0, value.0) != 0 {
                return Err(Error::Python);
            }
            slices.tick(1);
        }
        Ok(result.into_raw())
    })
}

/// The stored texts of touched names, concatenated, with each one's end and
/// storage (true for Latin-1); None when a name is not a text a table could
/// hold, so it cannot be compared.
unsafe fn touched_texts(names: &Owned) -> Result<Option<(Vec<u8>, Vec<(usize, bool)>)>> {
    unsafe {
        let total = PyTuple_Size(names.0) as usize;
        let (mut points, mut encoded) = (Vec::new(), Vec::new());
        let (mut bytes, mut spans) = (Vec::new(), vector(total)?);
        let mut slices = Slices::new();
        for index in 0..total {
            let Some(text) = stored_text(PyTuple_GetItem(names.0, index as Py_ssize_t), &mut points, &mut encoded)? else {
                return Ok(None);
            };
            let (stored, latin1) = match text {
                Text::Latin1(stored) => (stored, true),
                Text::Utf16(stored) => (stored, false),
            };
            bytes.try_reserve(stored.len()).map_err(|_| Failure::Memory)?;
            bytes.extend_from_slice(stored);
            spans.push((bytes.len(), latin1));
            slices.tick(1 + stored.len() / 64);
        }
        Ok(Some((bytes, spans)))
    }
}

/// Touched names from `touched_texts`: without the GIL.
fn touched_of(bytes: &[u8], spans: &[(usize, bool)]) -> std::result::Result<Touched, Failure> {
    let mut touched = Touched::new();
    let mut start = 0;
    for &(end, latin1) in spans {
        let stored = &bytes[start..end];
        touched.insert(if latin1 { Text::Latin1(stored) } else { Text::Utf16(stored) })?;
        start = end;
    }
    touched.seal()?;
    Ok(touched)
}
