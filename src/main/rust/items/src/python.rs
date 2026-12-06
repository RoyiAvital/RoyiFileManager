//! The CPython side (limited API, python3.dll): the calling thread of a scan
//! and the module functions; python_table.rs builds tables from Python columns
//! and reads them. Every exported function runs under `boundary`, which turns
//! a Rust panic into RuntimeError, because PyO3-style PanicException (a
//! BaseException) would bypass the scan workers' handlers.
//!
//! Work that holds the GIL over many objects hands it to the Qt thread about
//! every BUDGET and sleeps briefly so Qt can paint: a bare release does not
//! hand the GIL over (Done/FSPaneArch002.md R04, LatestJobs).

#![allow(non_snake_case, non_camel_case_types, clippy::missing_safety_doc)]

use crate::keys::{self, Points, Scratch};
use crate::pipeline::{self, Request, Shared};
use crate::record::{self, HEADER};
use crate::segment::{Segment, Table, Values, SEG};
use crate::table::name_order;
use crate::win::{format_message, FILE_ATTRIBUTE_REPARSE_POINT};
use crate::Failure;
use std::ffi::{c_char, c_int, c_long, c_ulong, c_void, CStr};
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::ptr::null_mut;
use std::sync::{Arc, OnceLock};
use std::time::{Duration, Instant};

#[path = "python_table.rs"]
mod tables;

type Py_ssize_t = isize;

#[repr(C)]
pub struct PyObject {
    _private: [u8; 0],
}

#[repr(C)]
pub struct PyThreadState {
    _private: [u8; 0],
}

#[repr(C)]
struct PyMethodDef {
    name: *const c_char,
    method: *const c_void,
    flags: c_int,
    doc: *const c_char,
}

unsafe impl Sync for PyMethodDef {}

#[repr(C)]
struct PyModuleDefBase {
    refcount: Py_ssize_t,
    kind: *mut c_void,
    init: *const c_void,
    index: Py_ssize_t,
    copy: *mut PyObject,
}

#[repr(C)]
struct PyModuleDef {
    base: PyModuleDefBase,
    name: *const c_char,
    doc: *const c_char,
    size: Py_ssize_t,
    methods: *const PyMethodDef,
    slots: *mut c_void,
    traverse: *mut c_void,
    clear: *mut c_void,
    free: *mut c_void,
}

#[repr(C)]
struct Py_buffer {
    buf: *mut c_void,
    obj: *mut PyObject,
    len: Py_ssize_t,
    itemsize: Py_ssize_t,
    readonly: c_int,
    ndim: c_int,
    format: *mut c_char,
    shape: *mut Py_ssize_t,
    strides: *mut Py_ssize_t,
    suboffsets: *mut Py_ssize_t,
    internal: *mut c_void,
}

type Destructor = unsafe extern "C" fn(*mut PyObject);

#[link(name = "python3", kind = "raw-dylib")]
unsafe extern "C" {
    fn PyModule_Create2(definition: *mut PyModuleDef, api: c_int) -> *mut PyObject;
    fn PyModule_AddObjectRef(module: *mut PyObject, name: *const c_char, value: *mut PyObject) -> c_int;
    fn PyModule_AddIntConstant(module: *mut PyObject, name: *const c_char, value: c_long) -> c_int;
    fn PyImport_ImportModule(name: *const c_char) -> *mut PyObject;
    fn PyObject_GetAttrString(object: *mut PyObject, name: *const c_char) -> *mut PyObject;
    fn PyObject_CallNoArgs(callable: *mut PyObject) -> *mut PyObject;
    fn PyObject_CallObject(callable: *mut PyObject, arguments: *mut PyObject) -> *mut PyObject;
    fn PyObject_IsTrue(object: *mut PyObject) -> c_int;
    fn PyObject_Type(object: *mut PyObject) -> *mut PyObject;
    fn PyCallable_Check(object: *mut PyObject) -> c_int;
    fn PyObject_GetBuffer(object: *mut PyObject, view: *mut Py_buffer, flags: c_int) -> c_int;
    fn PyBuffer_Release(view: *mut Py_buffer);
    fn Py_IncRef(object: *mut PyObject);
    fn Py_DecRef(object: *mut PyObject);
    fn Py_BuildValue(format: *const c_char, ...) -> *mut PyObject;
    fn PyErr_SetString(kind: *mut PyObject, message: *const c_char);
    fn PyErr_SetObject(kind: *mut PyObject, value: *mut PyObject);
    fn PyErr_NoMemory() -> *mut PyObject;
    fn PyErr_Occurred() -> *mut PyObject;
    fn PyErr_Clear();
    fn PyEval_SaveThread() -> *mut PyThreadState;
    fn PyEval_RestoreThread(state: *mut PyThreadState);
    fn PyLong_FromLongLong(value: i64) -> *mut PyObject;
    fn PyLong_FromUnsignedLongLong(value: u64) -> *mut PyObject;
    fn PyLong_AsUnsignedLong(object: *mut PyObject) -> c_ulong;
    fn PyLong_AsLongLongAndOverflow(object: *mut PyObject, overflow: *mut c_int) -> i64;
    fn PyFloat_FromDouble(value: f64) -> *mut PyObject;
    fn PyFloat_AsDouble(object: *mut PyObject) -> f64;
    fn PyBool_FromLong(value: c_long) -> *mut PyObject;
    fn PyUnicode_DecodeLatin1(text: *const c_char, size: Py_ssize_t, errors: *const c_char) -> *mut PyObject;
    fn PyUnicode_DecodeUTF16(text: *const c_char, size: Py_ssize_t, errors: *const c_char,
        byte_order: *mut c_int) -> *mut PyObject;
    fn PyUnicode_DecodeUTF32(text: *const c_char, size: Py_ssize_t, errors: *const c_char,
        byte_order: *mut c_int) -> *mut PyObject;
    fn PyUnicode_FromWideChar(text: *const u16, size: Py_ssize_t) -> *mut PyObject;
    fn PyUnicode_FromString(text: *const c_char) -> *mut PyObject;
    fn PyUnicode_AsWideCharString(object: *mut PyObject, size: *mut Py_ssize_t) -> *mut u16;
    fn PyUnicode_AsUCS4(object: *mut PyObject, buffer: *mut u32, length: Py_ssize_t, copy_null: c_int) -> *mut u32;
    fn PyUnicode_AsUTF8AndSize(object: *mut PyObject, size: *mut Py_ssize_t) -> *const c_char;
    fn PyUnicode_GetLength(object: *mut PyObject) -> Py_ssize_t;
    fn PyMem_Free(memory: *mut c_void);
    fn PyBytes_FromStringAndSize(text: *const c_char, size: Py_ssize_t) -> *mut PyObject;
    fn PyBytes_AsString(object: *mut PyObject) -> *mut c_char;
    fn PyBytes_AsStringAndSize(object: *mut PyObject, buffer: *mut *mut c_char, length: *mut Py_ssize_t) -> c_int;
    fn PyTuple_New(size: Py_ssize_t) -> *mut PyObject;
    fn PyTuple_SetItem(tuple: *mut PyObject, index: Py_ssize_t, item: *mut PyObject) -> c_int;
    fn PyObject_GC_UnTrack(object: *mut c_void);
    fn PyTuple_GetItem(tuple: *mut PyObject, index: Py_ssize_t) -> *mut PyObject;
    fn PyTuple_Size(tuple: *mut PyObject) -> Py_ssize_t;
    fn PySequence_Tuple(object: *mut PyObject) -> *mut PyObject;
    fn PyDict_New() -> *mut PyObject;
    fn PyDict_SetItem(dict: *mut PyObject, key: *mut PyObject, value: *mut PyObject) -> c_int;
    fn PyDict_Next(dict: *mut PyObject, position: *mut Py_ssize_t, key: *mut *mut PyObject,
        value: *mut *mut PyObject) -> c_int;
    fn PyCapsule_New(pointer: *mut c_void, name: *const c_char, destructor: Option<Destructor>) -> *mut PyObject;
    fn PyCapsule_GetPointer(capsule: *mut PyObject, name: *const c_char) -> *mut c_void;
    fn PyCapsule_IsValid(capsule: *mut PyObject, name: *const c_char) -> c_int;
}

/// Longest GIL hold while creating or reading objects; then the GIL is handed to Qt.
const BUDGET: Duration = Duration::from_millis(4);
const HAND_OVER: Duration = Duration::from_millis(1);
/// The scan wakes at least this often to call `check_canceled`.
const WAKE: Duration = Duration::from_millis(10);
/// Win32 errors that send the caller to its fallback scanner, as before.
const UNSUPPORTED: [u32; 5] = [1, 50, 87, 120, 124];
const CAPSULE: &CStr = c"_items.Table";

struct Globals {
    none: *mut PyObject,
    true_: *mut PyObject,
    false_: *mut PyObject,
    str_type: *mut PyObject,
    int_type: *mut PyObject,
    float_type: *mut PyObject,
    bytes_type: *mut PyObject,
    dict_type: *mut PyObject,
    value_error: *mut PyObject,
    type_error: *mut PyObject,
    index_error: *mut PyObject,
    runtime_error: *mut PyObject,
    os_error: *mut PyObject,
}

unsafe impl Send for Globals {}
unsafe impl Sync for Globals {}

static GLOBALS: OnceLock<Globals> = OnceLock::new();

fn globals() -> &'static Globals {
    GLOBALS.get().expect("_items is initialized")
}

/// The head every object has in a CPython build with the GIL, as the stable ABI lays it out.
#[repr(C)]
struct ObjectHead {
    _refcount: Py_ssize_t,
    kind: *mut PyObject,
}

/// The exact type of `object`, as `type(object)`.
#[inline]
unsafe fn type_of(object: *mut PyObject) -> *mut PyObject {
    unsafe { (*object.cast::<ObjectHead>()).kind }
}

enum Error {
    /// A Python exception is already set.
    Python,
    Failure(Failure),
    Type(&'static CStr),
    Value(&'static CStr),
    Index(&'static CStr),
}

impl From<Failure> for Error {
    fn from(failure: Failure) -> Error {
        Error::Failure(failure)
    }
}

type Result<T> = std::result::Result<T, Error>;

unsafe fn object(pointer: *mut PyObject) -> Result<*mut PyObject> {
    if pointer.is_null() { Err(Error::Python) } else { Ok(pointer) }
}

/// A strong reference released on drop (with the GIL held).
struct Owned(*mut PyObject);

impl Owned {
    unsafe fn new(pointer: *mut PyObject) -> Result<Owned> {
        unsafe { object(pointer).map(Owned) }
    }
    fn into_raw(self) -> *mut PyObject {
        let pointer = self.0;
        std::mem::forget(self);
        pointer
    }
}

impl Drop for Owned {
    fn drop(&mut self) {
        unsafe { Py_DecRef(self.0) }
    }
}

unsafe fn new_none() -> *mut PyObject {
    let none = globals().none;
    unsafe { Py_IncRef(none) };
    none
}

unsafe fn raise(error: Error) {
    let globals = globals();
    unsafe {
        match error {
            Error::Python => {}
            Error::Type(message) => PyErr_SetString(globals.type_error, message.as_ptr()),
            Error::Value(message) => PyErr_SetString(globals.value_error, message.as_ptr()),
            Error::Index(message) => PyErr_SetString(globals.index_error, message.as_ptr()),
            Error::Failure(Failure::Memory) => {
                PyErr_NoMemory();
            }
            Error::Failure(Failure::Record(error)) => {
                let message = std::ffi::CString::new(error.message()).unwrap();
                PyErr_SetString(globals.value_error, message.as_ptr());
            }
            Error::Failure(Failure::Win32(code)) => raise_os_error(code),
            Error::Failure(Failure::Thread(message)) => runtime_error(&format!("can't start new thread: {message}")),
            Error::Failure(Failure::Panic(message)) => runtime_error(&format!("_items internal error: {message}")),
            Error::Failure(Failure::Unsupported | Failure::Canceled) => runtime_error("_items: work stopped"),
        }
    }
}

unsafe fn runtime_error(message: &str) {
    let message = std::ffi::CString::new(message.replace('\0', " ")).unwrap();
    unsafe { PyErr_SetString(globals().runtime_error, message.as_ptr()) };
}

/// OSError(None, FormatError(code), None, code), as ctypes.WinError(code) raises.
unsafe fn raise_os_error(code: u32) {
    unsafe {
        let text = format_message(code);
        let result = (|| -> Result<()> {
            let arguments = Owned::new(PyTuple_New(4))?;
            PyTuple_SetItem(arguments.0, 0, new_none());
            PyTuple_SetItem(arguments.0, 1, object(PyUnicode_FromWideChar(text.as_ptr(), text.len() as Py_ssize_t))?);
            PyTuple_SetItem(arguments.0, 2, new_none());
            PyTuple_SetItem(arguments.0, 3, object(PyLong_FromUnsignedLongLong(code as u64))?);
            let error = Owned::new(PyObject_CallObject(globals().os_error, arguments.0))?;
            let kind = Owned::new(PyObject_Type(error.0))?;
            PyErr_SetObject(kind.0, error.0);
            Ok(())
        })();
        if result.is_err() && PyErr_Occurred().is_null() {
            PyErr_NoMemory();
        }
    }
}

fn boundary(work: impl FnOnce() -> Result<*mut PyObject>) -> *mut PyObject {
    match catch_unwind(AssertUnwindSafe(work)) {
        Ok(Ok(result)) => result,
        Ok(Err(error)) => {
            unsafe { raise(error) };
            null_mut()
        }
        Err(payload) => {
            let message = payload.downcast_ref::<&str>().map(|text| text.to_string())
                .or_else(|| payload.downcast_ref::<String>().cloned()).unwrap_or_else(|| "panic".into());
            unsafe { runtime_error(&format!("_items internal error: {message}")) };
            null_mut()
        }
    }
}

/// The GIL is released while this lives and taken back on drop, also when unwinding.
struct Released(*mut PyThreadState);

impl Released {
    fn new() -> Released {
        Released(unsafe { PyEval_SaveThread() })
    }
}

impl Drop for Released {
    fn drop(&mut self) {
        unsafe { PyEval_RestoreThread(self.0) }
    }
}

/// Lets a thread waiting for the GIL (Qt) take it, then takes it back.
fn hand_over() {
    let _released = Released::new();
    std::thread::sleep(HAND_OVER);
}

unsafe fn call_check(check: *mut PyObject) -> Result<()> {
    unsafe {
        let result = object(PyObject_CallNoArgs(check))?;
        Py_DecRef(result);
    }
    Ok(())
}

fn arguments<'a, const N: usize>(args: *const *mut PyObject, count: Py_ssize_t, message: &'static CStr)
    -> Result<&'a [*mut PyObject; N]> {
    if count != N as Py_ssize_t {
        return Err(Error::Type(message));
    }
    Ok(unsafe { &*(args as *const [*mut PyObject; N]) })
}

unsafe fn wide(text: *mut PyObject, terminate: bool) -> Result<Vec<u16>> {
    unsafe {
        let mut size: Py_ssize_t = 0;
        let pointer = PyUnicode_AsWideCharString(text, &mut size);
        if pointer.is_null() {
            return Err(Error::Python);
        }
        let mut result = std::slice::from_raw_parts(pointer, size as usize).to_vec();
        PyMem_Free(pointer.cast());
        if result.contains(&0) {
            return Err(Error::Value(c"embedded null character in path"));
        }
        if terminate {
            result.push(0);
        }
        Ok(result)
    }
}

unsafe fn code_points(text: *mut PyObject, buffer: &mut Vec<u32>) -> Result<()> {
    unsafe {
        let length = PyUnicode_GetLength(text);
        if length < 0 {
            PyErr_Clear();
            return Err(Error::Type(c"names must be str"));
        }
        buffer.clear();
        buffer.resize(length as usize + 1, 0);
        if PyUnicode_AsUCS4(text, buffer.as_mut_ptr(), length + 1, 0).is_null() {
            return Err(Error::Python);
        }
        buffer.truncate(length as usize);
    }
    Ok(())
}

unsafe fn truth(value: *mut PyObject) -> Result<bool> {
    match unsafe { PyObject_IsTrue(value) } {
        -1 => Err(Error::Python),
        value => Ok(value != 0),
    }
}

unsafe fn sequence(value: *mut PyObject) -> Result<Owned> {
    unsafe { Owned::new(PySequence_Tuple(value)) }
}

unsafe fn bytes_of_u32(values: &[u32]) -> Result<*mut PyObject> {
    unsafe { object(PyBytes_FromStringAndSize(values.as_ptr().cast(), (values.len() * 4) as Py_ssize_t)) }
}

/// Hands the GIL to Qt about every BUDGET while a loop over entries holds it.
/// Work is counted in units (one per entry plus its text's length), so long
/// texts are checked as often as many short entries.
struct Slices {
    started: Instant,
    work: usize,
}

/// Units of work between two reads of the clock.
const CHECK: usize = 4096;

impl Slices {
    fn new() -> Slices {
        Slices { started: Instant::now(), work: 0 }
    }

    /// Call once per entry with its units of work.
    #[inline]
    fn tick(&mut self, work: usize) {
        self.work += work;
        if self.work >= CHECK {
            self.work = 0;
            if self.started.elapsed() > BUDGET {
                hand_over();
                self.started = Instant::now();
            }
        }
    }
}

// ---- Tables ----

unsafe extern "C" fn release_table(capsule: *mut PyObject) {
    unsafe {
        let pointer = PyCapsule_GetPointer(capsule, CAPSULE.as_ptr());
        if pointer.is_null() {
            PyErr_Clear();
        } else {
            drop(Box::from_raw(pointer.cast::<Arc<Table>>()));
        }
    }
}

unsafe fn table_capsule(table: Arc<Table>) -> Result<*mut PyObject> {
    let raw = Box::into_raw(Box::new(table));
    unsafe {
        let capsule = PyCapsule_New(raw.cast(), CAPSULE.as_ptr(), Some(release_table));
        if capsule.is_null() {
            drop(Box::from_raw(raw));
            return Err(Error::Python);
        }
        Ok(capsule)
    }
}

unsafe fn table_of<'a>(capsule: *mut PyObject) -> Result<&'a Arc<Table>> {
    unsafe {
        if PyCapsule_IsValid(capsule, CAPSULE.as_ptr()) == 0 {
            return Err(Error::Type(c"expected an _items table"));
        }
        Ok(&*PyCapsule_GetPointer(capsule, CAPSULE.as_ptr()).cast::<Arc<Table>>())
    }
}

/// The scanned table of a previous `Listing` of the location, for unchanged-refresh detection.
unsafe fn previous_of(listing: *mut PyObject) -> Result<Option<Arc<Table>>> {
    unsafe {
        if listing == globals().none {
            return Ok(None);
        }
        let capsule = Owned::new(PyObject_GetAttrString(listing, c"_table".as_ptr()))?;
        if PyCapsule_IsValid(capsule.0, CAPSULE.as_ptr()) == 0 {
            return Ok(None);
        }
        let table = table_of(capsule.0)?;
        Ok(table.scope.is_some().then(|| table.clone()))
    }
}

// ---- scan ----

/// Waits with the GIL released until the enumeration ends, calling
/// `check_canceled` every WAKE. False: the folder equals the previous table.
unsafe fn await_enumeration(shared: &Shared, check: *mut PyObject) -> Result<bool> {
    loop {
        let (enumerated, changed) = {
            let _released = Released::new();
            shared.wait(Some(WAKE), |state| state.enumerated.is_some(),
                |state| (state.enumerated.as_ref().map(|outcome| outcome.is_ok()), state.difference.is_some()))
        };
        unsafe { call_check(check)? };
        match enumerated {
            Some(true) => return Ok(changed),
            Some(false) => {
                let failure = shared.lock().enumerated.take().and_then(|outcome| outcome.err());
                return Err(Error::Failure(failure.unwrap_or(Failure::Canceled)));
            }
            None => {}
        }
    }
}

/// Waits for the order with the GIL released, calling `check_canceled` every
/// WAKE: after a late difference from the previous listing, the keys and the
/// sort of the whole folder are still ahead.
unsafe fn await_order(shared: &Shared, check: *mut PyObject) -> Result<()> {
    loop {
        let ordered = {
            let _released = Released::new();
            shared.wait(Some(WAKE), |state| state.ordered.is_some(), |state| state.ordered.is_some())
        };
        if ordered {
            return Ok(());
        }
        unsafe { call_check(check)? };
    }
}

struct CancelOnDrop<'a>(&'a Shared);

impl Drop for CancelOnDrop<'_> {
    fn drop(&mut self) {
        self.0.cancel();
    }
}

/// scan(path, join_prefix, link_tags, check_canceled, previous) -> None | previous | (scope, table)
unsafe extern "C" fn scan(_module: *mut PyObject, args: *const *mut PyObject, count: Py_ssize_t) -> *mut PyObject {
    boundary(|| unsafe { scan_folder(args, count) })
}

unsafe fn scan_folder(args: *const *mut PyObject, count: Py_ssize_t) -> Result<*mut PyObject> {
    let [path, prefix, tags, check, previous_listing] =
        *arguments::<5>(args, count, c"scan() takes 5 arguments")?;
    let request_path = unsafe { wide(path, true)? };
    let join_prefix = unsafe { wide(prefix, false)? };
    let tags = unsafe { sequence(tags)? };
    let mut link_tags = Vec::new();
    for index in 0..unsafe { PyTuple_Size(tags.0) } {
        let value = unsafe { PyLong_AsUnsignedLong(PyTuple_GetItem(tags.0, index)) };
        if value == c_ulong::MAX && unsafe { !PyErr_Occurred().is_null() } {
            return Err(Error::Python);
        }
        link_tags.push(value);
    }
    if unsafe { PyCallable_Check(check) } == 0 {
        return Err(Error::Type(c"check_canceled must be callable"));
    }
    let previous = unsafe { previous_of(previous_listing)? };
    let request = Request { path: request_path, join_prefix, link_tags, previous };
    let shared = Shared::default();
    let opened = {
        let _released = Released::new();
        pipeline::open(&request)
    };
    let built: Result<Option<Owned>> = match opened {
        Err(failure) => Err(Error::Failure(failure)),
        Ok(opened) => std::thread::scope(|scope| {
            // Any exit, unwinding included, tells the threads to stop.
            let _cancel = CancelOnDrop(&shared);
            let (shared, request) = (&shared, &request);
            let mut threads = Vec::new();
            if opened.complete() {
                // The folder ended within the batches `open` read: decoded, keyed and sorted here, without threads.
                let _released = Released::new();
                pipeline::enumerate(shared, request, opened);
                pipeline::order(shared);
            } else {
                threads.push(std::thread::Builder::new().name("items-enumerate".into())
                    .spawn_scoped(scope, move || pipeline::enumerate(shared, request, opened))
                    .map_err(|error| Failure::Thread(error.to_string()))?);
                threads.push(std::thread::Builder::new().name("items-order".into())
                    .spawn_scoped(scope, move || pipeline::order(shared))
                    .map_err(|error| Failure::Thread(error.to_string()))?);
            }
            let outcome = (|| -> Result<Option<Owned>> {
                if !unsafe { await_enumeration(shared, check)? } {
                    return Ok(None);
                }
                unsafe { await_order(shared, check)? };
                unsafe { scope_and_table(shared) }.map(Some)
            })();
            if outcome.is_err() {
                shared.cancel();
            }
            // The GIL stays free while the threads finish their current kernel call, sort or free.
            let _released = Released::new();
            for thread in threads {
                let _ = thread.join();
            }
            drop(_released);
            outcome
        }),
    };
    match built {
        Err(Error::Failure(Failure::Unsupported)) => Ok(unsafe { new_none() }),
        Err(Error::Failure(Failure::Win32(code))) if UNSUPPORTED.contains(&code) => Ok(unsafe { new_none() }),
        Err(error) => Err(error),
        Ok(None) => {
            unsafe { Py_IncRef(previous_listing) };
            Ok(previous_listing)
        }
        Ok(Some(result)) => Ok(result.into_raw()),
    }
}

/// The result of a complete scan: the scope and the table, which takes the
/// segments and the order from `shared`.
unsafe fn scope_and_table(shared: &Shared) -> Result<Owned> {
    let mut state = shared.lock();
    let ordered = match state.ordered.take() {
        Some(Ok(Some(ordered))) => ordered,
        Some(Err(failure)) => return Err(Error::Failure(failure)),
        _ => return Err(Error::Failure(Failure::Panic("the order is missing".into()))),
    };
    let segments = std::mem::take(&mut state.segments);
    let scope = state.scope.expect("scope is set before entries");
    drop(state);
    let table = Arc::new(Table::new(segments, Some(scope), ordered, None, Vec::new()));
    unsafe {
        let scope_tuple = Owned::new(PyTuple_New(2))?;
        PyTuple_SetItem(scope_tuple.0, 0, object(PyLong_FromUnsignedLongLong(scope.0))?);
        PyTuple_SetItem(scope_tuple.0, 1, object(PyBytes_FromStringAndSize(scope.1.as_ptr().cast(), 16))?);
        let capsule = Owned::new(table_capsule(table)?)?;
        let result = Owned::new(PyTuple_New(2))?;
        PyTuple_SetItem(result.0, 0, scope_tuple.into_raw());
        PyTuple_SetItem(result.0, 1, capsule.into_raw());
        Ok(result)
    }
}

// ---- Test hooks ----

/// natural_keys(names, is_dir, ascending) -> tuple[str]: per entry,
/// ('1' if is_dir ^ ascending else '0') + natural_key(name); the key's
/// reference check against Python, over every code point.
unsafe extern "C" fn natural_keys(_module: *mut PyObject, args: *const *mut PyObject, count: Py_ssize_t) -> *mut PyObject {
    boundary(|| unsafe {
        let [names, flags, ascending] = *arguments::<3>(args, count, c"natural_keys() takes 3 arguments")?;
        let names = sequence(names)?;
        let flags = sequence(flags)?;
        let ascending = truth(ascending)?;
        let total = PyTuple_Size(names.0);
        if PyTuple_Size(flags.0) != total {
            return Err(Error::Value(c"names and is_dir differ in length"));
        }
        let result = Owned::new(PyTuple_New(total))?;
        let (mut text, mut key, mut latin1) = (Vec::new(), Vec::new(), Vec::new());
        let mut scratch = Scratch::default();
        for index in 0..total {
            code_points(PyTuple_GetItem(names.0, index), &mut text)?;
            let directory = truth(PyTuple_GetItem(flags.0, index))?;
            key.clear();
            key.push(if directory ^ ascending { b'1' as u32 } else { b'0' as u32 });
            keys::code_points(&text, &mut scratch, &mut Points(&mut key));
            let item = if key.iter().all(|&code| code < 256) {
                latin1.clear();
                latin1.extend(key.iter().map(|&code| code as u8));
                PyUnicode_DecodeLatin1(latin1.as_ptr().cast(), latin1.len() as Py_ssize_t, null_mut())
            } else {
                let mut order: c_int = -1;
                PyUnicode_DecodeUTF32(key.as_ptr().cast(), (key.len() * 4) as Py_ssize_t, c"surrogatepass".as_ptr(), &mut order)
            };
            PyTuple_SetItem(result.0, index, object(item)?);
        }
        Ok(result.into_raw())
    })
}

/// parse_batches(batches, link_tags) -> (names, is_dir, sizes, mtimes_ns,
/// attributes, created_ns, identities, link_indices): the scan's record
/// decoding on given buffers, without link follow-up, read back through a
/// table; the parity check against records().
unsafe extern "C" fn parse_batches(_module: *mut PyObject, args: *const *mut PyObject, count: Py_ssize_t) -> *mut PyObject {
    boundary(|| unsafe {
        let [batches, tags] = *arguments::<2>(args, count, c"parse_batches() takes 2 arguments")?;
        let batches = sequence(batches)?;
        let tags = sequence(tags)?;
        let mut link_tags = Vec::new();
        for index in 0..PyTuple_Size(tags.0) {
            let value = PyLong_AsUnsignedLong(PyTuple_GetItem(tags.0, index));
            if value == c_ulong::MAX && !PyErr_Occurred().is_null() {
                return Err(Error::Python);
            }
            link_tags.push(value);
        }
        let mut segments = vec![Segment::new()?];
        let mut links = Vec::new();
        let mut total = 0usize;
        for index in 0..PyTuple_Size(batches.0) {
            let mut data: *mut c_char = null_mut();
            let mut length: Py_ssize_t = 0;
            if PyBytes_AsStringAndSize(PyTuple_GetItem(batches.0, index), &mut data, &mut length) != 0 {
                return Err(Error::Python);
            }
            let data = std::slice::from_raw_parts(data.cast::<u8>(), length as usize);
            record::for_each(data, |record| -> std::result::Result<(), Failure> {
                if record.attributes & FILE_ATTRIBUTE_REPARSE_POINT != 0 && link_tags.contains(&record.tag) {
                    links.push(total);
                }
                if segments.last().unwrap().is_full() {
                    segments.push(Segment::new()?);
                }
                segments.last_mut().unwrap().push(&record, &Values::of(&record))?;
                total += 1;
                Ok(())
            })?;
        }
        let segments: Vec<Arc<Segment>> = segments.into_iter().map(Arc::new).collect();
        let ordered = name_order(&segments, None)?;
        let table = Table::new(segments, None, ordered, None, Vec::new());
        let result = Owned::new(PyTuple_New(8))?;
        for (index, field) in tables::SCAN_FIELDS.into_iter().enumerate() {
            PyTuple_SetItem(result.0, index as Py_ssize_t, tables::column_object(&table, field)?);
        }
        let indices = Owned::new(PyTuple_New(links.len() as Py_ssize_t))?;
        for (position, &link) in links.iter().enumerate() {
            PyTuple_SetItem(indices.0, position as Py_ssize_t, object(PyLong_FromUnsignedLongLong(link as u64))?);
        }
        PyTuple_SetItem(result.0, 7, indices.into_raw());
        Ok(result.into_raw())
    })
}

// ---- Module ----

const FASTCALL: c_int = 0x80;

macro_rules! method {
    ($function:path, $name:literal, $doc:literal) => {
        PyMethodDef { name: $name.as_ptr(), method: $function as *const c_void, flags: FASTCALL, doc: $doc.as_ptr() }
    };
}

static METHODS: [PyMethodDef; 15] = [
    method!(scan, c"scan", c"scan(path, join_prefix, link_tags, check_canceled, previous) -> None | previous | (scope, table)"),
    method!(tables::build, c"build",
        c"build(names, is_dir, sizes, mtimes_ns, attributes, created_ns, identities, labels, extras) -> table"),
    method!(tables::count, c"count", c"count(table) -> int"),
    method!(tables::column, c"column", c"column(table, field) -> tuple, bytes for IDENTITIES, or None for LABELS without labels"),
    method!(tables::get, c"get", c"get(table, field, index) -> one value of the field"),
    method!(tables::sort, c"sort", c"sort(table, field, ascending, overlay) -> bytes of uint32 entry indices"),
    method!(tables::filter, c"filter",
        c"filter(table, order, (field, operator, operand)[, check[, positions]]) -> bytes of uint32 entry indices or positions"),
    method!(tables::first, c"first", c"first(table, order, (field, operator, operand)[, check]) -> position in order, or -1"),
    method!(tables::folders, c"folders", c"folders(table) -> bytes of uint32 entry indices, in Name order"),
    method!(tables::find, c"find", c"find(table, name) -> entry index, or -1"),
    method!(tables::equal, c"equal", c"equal(table, other) -> bool"),
    method!(tables::reconcile, c"reconcile", c"reconcile(previous, current[, touched]) -> dict | None"),
    method!(natural_keys, c"natural_keys", c"natural_keys(names, is_dir, ascending) -> tuple[str]"),
    method!(parse_batches, c"parse_batches", c"parse_batches(batches, link_tags) -> 8 columns"),
    PyMethodDef { name: std::ptr::null(), method: std::ptr::null(), flags: 0, doc: std::ptr::null() },
];

static mut DEFINITION: PyModuleDef = PyModuleDef {
    base: PyModuleDefBase { refcount: 1, kind: null_mut(), init: std::ptr::null(), index: 0, copy: null_mut() },
    name: c"_items".as_ptr(),
    doc: c"Native item tables (Done/FSPaneArch003.md).".as_ptr(),
    size: -1,
    methods: &METHODS as *const PyMethodDef,
    slots: null_mut(),
    traverse: null_mut(),
    clear: null_mut(),
    free: null_mut(),
};

unsafe fn initialize() -> Result<*mut PyObject> {
    unsafe {
        if GLOBALS.get().is_none() {
            let builtins = Owned::new(PyImport_ImportModule(c"builtins".as_ptr()))?;
            let get = |name: &CStr| object(PyObject_GetAttrString(builtins.0, name.as_ptr()));
            let _ = GLOBALS.set(Globals {
                none: object(Py_BuildValue(c"".as_ptr()))?,
                true_: get(c"True")?,
                false_: get(c"False")?,
                str_type: get(c"str")?,
                int_type: get(c"int")?,
                float_type: get(c"float")?,
                bytes_type: get(c"bytes")?,
                dict_type: get(c"dict")?,
                value_error: get(c"ValueError")?,
                type_error: get(c"TypeError")?,
                index_error: get(c"IndexError")?,
                runtime_error: get(c"RuntimeError")?,
                os_error: get(c"OSError")?,
            });
        }
        let module = Owned::new(PyModule_Create2(&raw mut DEFINITION, 3))?;
        let version = std::ffi::CString::new(crate::unicode::UNICODE_VERSION).unwrap();
        let text = Owned::new(PyUnicode_FromString(version.as_ptr()))?;
        if PyModule_AddObjectRef(module.0, c"UNICODE_VERSION".as_ptr(), text.0) != 0
            || PyModule_AddIntConstant(module.0, c"HEADER_SIZE".as_ptr(), HEADER as c_long) != 0
            || PyModule_AddIntConstant(module.0, c"SEGMENT_SIZE".as_ptr(), SEG as c_long) != 0
            || tables::FIELDS.iter().any(|&(name, code)| PyModule_AddIntConstant(module.0, name.as_ptr(), code) != 0) {
            return Err(Error::Python);
        }
        Ok(module.into_raw())
    }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn PyInit__items() -> *mut PyObject {
    match catch_unwind(|| unsafe { initialize() }) {
        Ok(Ok(module)) => module,
        Ok(Err(error)) => {
            if GLOBALS.get().is_some() {
                unsafe { raise(error) };
            }
            null_mut()
        }
        Err(_) => null_mut(),
    }
}
