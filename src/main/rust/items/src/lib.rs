//! `_items`: native item tables (Done/FSPaneArch003.md).
//!
//! Every `Listing` holds one table: an immutable column store of its entries,
//! filled by a scan or built from Python columns, and its Name order. Python
//! objects are created only for what is read.
//!
//! A scan runs as a pipeline: the enumerator thread reads and validates the
//! folder's records (pipeline.rs), the key thread builds natural keys and the
//! Name order while later records are still being read (keys.rs, sort.rs),
//! and the calling thread waits with the GIL released (python.rs). Queries on
//! a table (sort by any field, filters, name lookup, equality, reconciliation)
//! are in table.rs, the Filter Bar's matching in filter.rs; python_table.rs
//! builds tables from Python and reads them.
//!
//! Read-only: the module opens folders and links for attribute reads only.

pub mod filter;
pub mod keys;
pub mod pipeline;
pub mod record;
pub mod segment;
pub mod sort;
pub mod table;
pub mod unicode;
pub mod win;

#[cfg(not(test))]
mod python;

/// Why native work stopped. The Python boundary turns each into its exception.
#[derive(Debug)]
pub enum Failure {
    /// Not a native NTFS/ReFS folder: the caller uses its fallback scanner.
    Unsupported,
    /// A Win32 error code; the codes the fallback handles also mean Unsupported.
    Win32(u32),
    Record(record::RecordError),
    Memory,
    Canceled,
    Thread(String),
    Panic(String),
}

impl From<record::RecordError> for Failure {
    fn from(error: record::RecordError) -> Failure {
        Failure::Record(error)
    }
}
