//! Dump the schema model (the same one codegen reads) as JSON on stdout.
use fundingkit_schema::model::{camel, Ty, TypeDef};
use fundingkit_schema::{MODEL, SCHEMA_VERSION};
use serde_json::{json, Value};

fn ty(t: Ty) -> Value {
    match t {
        Ty::Str => json!({"kind": "string"}),
        Ty::Float => json!({"kind": "float"}),
        Ty::Int => json!({"kind": "int"}),
        Ty::Bool => json!({"kind": "bool"}),
        Ty::Named(n) => json!({"kind": "named", "name": n}),
        Ty::ListOf(n) => json!({"kind": "list", "name": n}),
    }
}

fn main() {
    let types: Vec<Value> = MODEL
        .iter()
        .map(|t| match t {
            TypeDef::Struct { name, doc, fields } => json!({
                "kind": "struct", "name": name, "doc": doc,
                "fields": fields.iter().map(|f| json!({
                    "name": f.name, "json": camel(f.name), "type": ty(f.ty),
                    "optional": f.optional, "doc": f.doc,
                })).collect::<Vec<_>>(),
            }),
            TypeDef::Enum { name, doc, variants } => json!({
                "kind": "enum", "name": name, "doc": doc, "variants": variants,
            }),
        })
        .collect();
    let out = json!({"version": SCHEMA_VERSION, "types": types});
    println!("{}", serde_json::to_string_pretty(&out).unwrap());
}
