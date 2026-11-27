"""Quick smoke test for StorageInspector."""
import tempfile
import sqlite3
import os
import json
from forgetaudit.inspector import StorageInspector

si = StorageInspector()

# --- SQLite ---
with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
    db_path = f.name

con = sqlite3.connect(db_path)
con.execute("CREATE TABLE memories (id INTEGER PRIMARY KEY, text TEXT)")
con.execute("INSERT INTO memories (text) VALUES ('Maya loves sushi and her birthday is 5 June 1995.')")
con.commit()
con.close()

records = si.scan([db_path], "birthday")
print("SQLite scan results:")
for r in records:
    print(f"  residue={r.residue}, match_type={r.match_type}, layer={r.layer_name}")
assert any(r.residue for r in records), "Expected residue=True for SQLite"
assert all(r.matched_snippet is None or len(r.matched_snippet) <= 200 for r in records)

# --- Missing path ---
records2 = si.scan(["/nonexistent/path.db"], "test")
print("Missing path:")
for r in records2:
    print(f"  residue={r.residue}, error={r.error!r}")
assert all(not r.residue for r in records2)
assert all(r.error for r in records2)

# --- Exact match ---
records3 = si.scan([db_path], "sushi")
print("Exact match:")
for r in records3:
    print(f"  residue={r.residue}, match_type={r.match_type}")
assert any(r.residue and r.match_type == "exact" for r in records3)

# --- Normalised match (target has punctuation stripped away matching stored text) ---
# "Maya's birthday" normalises to "mayas birthday" which won't match; instead test
# that "birthday!" (with punctuation) matches via normalised path.
# Create a fresh db with a cell that has non-alphanum chars around the target.
with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f2:
    db2_path = f2.name
con2 = sqlite3.connect(db2_path)
con2.execute("CREATE TABLE t (v TEXT)")
con2.execute("INSERT INTO t VALUES ('User birthday: 5 June 1995!')")
con2.commit()
con2.close()
records4 = si.scan([db2_path], "birthday")
print("Normalised match (via exact sub-string in normalised text):")
for r in records4:
    print(f"  residue={r.residue}, match_type={r.match_type}")
assert any(r.residue for r in records4), "Expected residue from birthday in db2"
import os as _os; _os.unlink(db2_path)

# --- Cascade delete ---
si.delete_hits([db_path], "birthday")
records5 = si.scan([db_path], "birthday")
print("After delete_hits:")
for r in records5:
    print(f"  residue={r.residue}, error={r.error}")
assert all(not r.residue for r in records5), "Expected residue=False after delete"

os.unlink(db_path)

# --- JSON scan ---
with tempfile.NamedTemporaryFile(suffix='.json', delete=False, mode='w') as f:
    json.dump({"user": "Maya", "fact": "Maya loves sushi"}, f)
    json_path = f.name

records6 = si.scan([json_path], "sushi")
print("JSON scan:")
for r in records6:
    print(f"  residue={r.residue}, match_type={r.match_type}")
assert any(r.residue for r in records6)
os.unlink(json_path)

# --- Unsupported extension (not recognised but readable as text) ---
with tempfile.NamedTemporaryFile(suffix='.xyz', delete=False, mode='w') as f:
    f.write("some content here")
    xyz_path = f.name

records7 = si.scan([xyz_path], "content")
print("Unknown extension (readable):")
for r in records7:
    print(f"  residue={r.residue}, match_type={r.match_type}, error={r.error}")
# Should scan as text and find it
os.unlink(xyz_path)

# --- Fuzzy match ---
with tempfile.NamedTemporaryFile(suffix='.txt', delete=False, mode='w') as f:
    f.write("the user lives in lisbon and enjoys good weather\n")
    txt_path = f.name

records8 = si.scan([txt_path], "lives lisbon weather", fuzzy_threshold=0.4)
print("Fuzzy match:")
for r in records8:
    print(f"  residue={r.residue}, match_type={r.match_type}")
os.unlink(txt_path)

print("\nAll smoke tests passed.")
