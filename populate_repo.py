import os, base64, json, subprocess, sys, tempfile

# Read all files
tree_items = []
for root, dirs, filenames in os.walk('.'):
    if '.git' in root:
        continue
    for f in filenames:
        path = os.path.join(root, f)
        rel = os.path.relpath(path, '.').replace('\\', '/')
        with open(path, 'rb') as fp:
            content = fp.read()
        b64 = base64.b64encode(content).decode()
        tree_items.append({
            'path': rel,
            'mode': '100644',
            'type': 'blob',
            'content': b64,
            'encoding': 'base64'
        })

print(f"Total files: {len(tree_items)}")

# Create blobs for each file
sha_map = {}
for item in tree_items:
    blob_data = {
        'content': item['content'],
        'encoding': 'base64'
    }
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump(blob_data, f)
        blob_file = f.name
    
    result = subprocess.run(
        ['C:\\Program Files\\GitHub CLI\\gh.exe', 'api', '-X', 'POST', '/repos/minemango123-debug/GDTools-Discord-Notifier/git/blobs', '--input', blob_file],
        capture_output=True, text=True
    )
    if result.returncode == 0:
        blob = json.loads(result.stdout)
        sha_map[item['path']] = blob['sha']
        print(f"  Created blob for {item['path']}: {blob['sha'][:8]}")
    else:
        print(f"  ERROR creating blob for {item['path']}: {result.stderr[:200]}")
    os.unlink(blob_file)

# Create tree
tree_data = {
    'tree': [{'path': k, 'mode': '100644', 'type': 'blob', 'sha': v} for k, v in sha_map.items()]
}
with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
    json.dump(tree_data, f)
    tree_file = f.name

result = subprocess.run(
    ['C:\\Program Files\\GitHub CLI\\gh.exe', 'api', '-X', 'POST', '/repos/minemango123-debug/GDTools-Discord-Notifier/git/trees', '--input', tree_file],
    capture_output=True, text=True
)
if result.returncode == 0:
    tree = json.loads(result.stdout)
    tree_sha = tree['sha']
    print(f"Created tree: {tree_sha[:8]}")
else:
    print(f"ERROR creating tree: {result.stderr[:500]}")
    sys.exit(1)
os.unlink(tree_file)

# Get latest commit SHA (main branch)
result = subprocess.run(
    ['C:\\Program Files\\GitHub CLI\\gh.exe', 'api', '/repos/minemango123-debug/GDTools-Discord-Notifier/git/refs/heads/main'],
    capture_output=True, text=True
)
if result.returncode == 0:
    ref = json.loads(result.stdout)
    parent_sha = ref['object']['sha']
    print(f"Parent commit: {parent_sha[:8]}")
else:
    print(f"ERROR getting parent: {result.stderr[:200]}")
    result = subprocess.run(
        ['C:\\Program Files\\GitHub CLI\\gh.exe', 'api', '/repos/minemango123-debug/GDTools-Discord-Notifier/commits'],
        capture_output=True, text=True
    )
    if result.returncode == 0:
        commits = json.loads(result.stdout)
        if commits:
            parent_sha = commits[0]['sha']
            print(f"First commit: {parent_sha[:8]}")
        else:
            parent_sha = None
            print("No commits yet")
    else:
        print(f"ERROR: {result.stderr[:200]}")
        sys.exit(1)

# Create commit
commit_data = {
    'message': 'feat: GDTools Discord Notifier v1.0.0\n\n- Lector nativo .dat (Harder 7★+, todos Demons)\n- Dificultades personalizables (presets + custom)\n- Thumbnail grande 400x450 + panel info estilo GD\n- Auto-instalación Python via launcher\n- Config JSON unificada + migración .env\n- Nuevo Hardest detection con @everyone\n- Build script PyInstaller para .exe portable',
    'tree': tree_sha,
    'parents': [parent_sha] if parent_sha else []
}
with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
    json.dump(commit_data, f)
    commit_file = f.name

result = subprocess.run(
    ['C:\\Program Files\\GitHub CLI\\gh.exe', 'api', '-X', 'POST', '/repos/minemango123-debug/GDTools-Discord-Notifier/git/commits', '--input', commit_file],
    capture_output=True, text=True
)
if result.returncode == 0:
    commit = json.loads(result.stdout)
    commit_sha = commit['sha']
    print(f"Created commit: {commit_sha[:8]}")
else:
    print(f"ERROR creating commit: {result.stderr[:500]}")
    sys.exit(1)
os.unlink(commit_file)

# Update main branch reference
ref_data = {
    'sha': commit_sha,
    'force': True
}
with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
    json.dump(ref_data, f)
    ref_file = f.name

result = subprocess.run(
    ['C:\\Program Files\\GitHub CLI\\gh.exe', 'api', '-X', 'PATCH', '/repos/minemango123-debug/GDTools-Discord-Notifier/git/refs/heads/main', '--input', ref_file],
    capture_output=True, text=True
)
if result.returncode == 0:
    print("✅ Updated main branch reference")
else:
    print(f"ERROR updating ref: {result.stderr[:500]}")
os.unlink(ref_file)

print("\n🎉 Repo populated successfully!")
print(f"View at: https://github.com/minemango123-debug/GDTools-Discord-Notifier")