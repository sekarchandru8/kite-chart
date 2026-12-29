//! Top-bar RAM meter: one pass over /proc (without the GIL) for the app's
//! process tree and system memory.

use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList};
use std::collections::{HashMap, HashSet};
use std::fs;

use crate::pyfloat::{py_round, py_round0, py_sum};

struct Proc {
    ppid: i64,
    name: String,
}

fn read_proc(pid: i64) -> Option<Proc> {
    let stat = fs::read(format!("/proc/{pid}/stat")).ok()?;
    let open = stat.iter().position(|&c| c == b'(')?;
    let close = stat.iter().rposition(|&c| c == b')')?;
    let name = String::from_utf8_lossy(&stat[open + 1..close]).into_owned();
    let rest = std::str::from_utf8(stat.get(close + 2..)?).ok()?;
    let ppid = rest.split_whitespace().nth(1)?.parse().ok()?;
    Some(Proc { ppid, name })
}

/// PSS in kB (falls back to RSS); 0 if the process vanished.
fn proc_kb(pid: i64) -> i64 {
    for (path, key) in [(format!("/proc/{pid}/smaps_rollup"), "Pss:"), (format!("/proc/{pid}/status"), "VmRSS:")] {
        if let Ok(text) = fs::read_to_string(&path) {
            for line in text.lines() {
                if let Some(v) = line.strip_prefix(key) {
                    return v.split_whitespace().next().and_then(|n| n.parse().ok()).unwrap_or(0);
                }
            }
        }
    }
    0
}

fn descendants(roots: &[i64], children: &HashMap<i64, Vec<i64>>) -> Vec<i64> {
    let mut seen = HashSet::new();
    let mut out = Vec::new();
    let mut stack: Vec<i64> = roots.to_vec();
    while let Some(pid) = stack.pop() {
        if seen.insert(pid) {
            out.push(pid);
            if let Some(c) = children.get(&pid) {
                stack.extend(c);
            }
        }
    }
    out
}

struct Report {
    procs: Vec<(i64, String, f64)>,
    total_kb: i64,
    avail_kb: i64,
}

fn scan(self_pid: i64) -> Report {
    let mut procs: HashMap<i64, Proc> = HashMap::new();
    let mut order: Vec<i64> = Vec::new();
    if let Ok(dir) = fs::read_dir("/proc") {
        for e in dir.flatten() {
            if let Some(pid) = e.file_name().to_str().and_then(|s| s.parse::<i64>().ok()) {
                if let Some(p) = read_proc(pid) {
                    order.push(pid);
                    procs.insert(pid, p);
                }
            }
        }
    }
    let mut children: HashMap<i64, Vec<i64>> = HashMap::new();
    for &pid in &order {
        let p = &procs[&pid];
        children.entry(p.ppid).or_default().push(pid);
    }
    let mut list: Vec<(i64, String, f64)> = descendants(&[self_pid], &children)
        .into_iter()
        .map(|p| {
            let name = procs.get(&p).map(|x| x.name.clone()).unwrap_or_else(|| "?".into());
            (p, name, py_round(proc_kb(p) as f64 / 1024.0, 1))
        })
        .filter(|x| x.2 > 0.0)
        .collect();
    list.sort_by(|a, b| b.2.partial_cmp(&a.2).unwrap_or(std::cmp::Ordering::Equal));

    let (mut total_kb, mut avail_kb) = (0, 0);
    if let Ok(text) = fs::read_to_string("/proc/meminfo") {
        for line in text.lines() {
            let mut it = line.splitn(2, ':');
            let (k, v) = (it.next().unwrap_or(""), it.next().unwrap_or(""));
            let v: i64 = v.split_whitespace().next().and_then(|n| n.parse().ok()).unwrap_or(0);
            match k {
                "MemTotal" => total_kb = v,
                "MemAvailable" => avail_kb = v,
                _ => {}
            }
        }
    }
    Report { procs: list, total_kb, avail_kb }
}

/// Everything /api/mem returns, as a dict ready for jsonify.
#[pyfunction]
pub fn mem_report<'py>(py: Python<'py>, self_pid: i64) -> PyResult<Bound<'py, PyDict>> {
    let r = py.detach(|| scan(self_pid));
    let procs = PyList::empty(py);
    for (pid, name, mb) in &r.procs {
        let d = PyDict::new(py);
        d.set_item("pid", pid)?;
        d.set_item("name", name)?;
        d.set_item("mb", mb)?;
        procs.append(d)?;
    }
    let out = PyDict::new(py);
    out.set_item("app_mb", py_round(py_sum(r.procs.iter().map(|p| p.2)), 1))?;
    out.set_item("procs", procs)?;
    out.set_item("sys_total_mb", py_round0(r.total_kb as f64 / 1024.0) as i64)?;
    out.set_item("sys_used_mb", py_round0((r.total_kb - r.avail_kb) as f64 / 1024.0) as i64)?;
    Ok(out)
}
