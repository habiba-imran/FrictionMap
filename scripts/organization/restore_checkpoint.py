"""Restore the verified readable checkpoint; optionally reverse intact restricted-cache quarantine."""
import argparse,hashlib,json,zipfile,os
from pathlib import Path
R=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--destination',type=Path,required=True);p.add_argument('--include-restricted-cache',action='store_true',help='Move the intact quarantined ancestor into the restored tree, preserving inaccessible cache permissions');a=p.parse_args()
dest=a.destination.resolve();assert not dest.exists(),'Choose a new directory; existing files are never overwritten'
c=json.loads((R/'archive/checkpoints/restorepoint.json').read_text());archive=R/c['archive']
with archive.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==c['zip_sha256']
with zipfile.ZipFile(archive) as z:
    for i in z.infolist():assert (dest/i.filename).resolve().is_relative_to(dest),'Unsafe archive path'
    dest.mkdir(parents=True)
    if a.include_restricted_cache:
        source=(R/'archive/restricted_test_cache/legacy_synthetic_remainder').resolve();target=(dest/'synthetic_dataset').resolve()
        assert source.is_relative_to(R/'archive') and target.is_relative_to(dest) and not target.exists()
        os.rename(source,target)
    z.extractall(dest)
for row in c['files']:
    with (dest/row['path']).open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==row['sha256'],row['path']
print('Restored and verified',len(c['files']),'files at',dest)
if not a.include_restricted_cache:print('The OS-restricted generated test-cache ancestor remains intact in archive/restricted_test_cache; use the explicit flag to reverse that quarantine too.')
