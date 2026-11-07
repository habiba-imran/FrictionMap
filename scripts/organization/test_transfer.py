"""Test the whole handoff outside its source tree with a cleared Python import path."""
import json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
parent=(ROOT/'docs/cleanup').resolve()
with tempfile.TemporaryDirectory(prefix='transfer-',dir=parent) as temporary:
    target=Path(temporary)/'zainab'
    assert target.resolve().is_relative_to(parent)
    shutil.copytree(ROOT/'handoff/zainab',target)
    env={**os.environ,'PYTHONPATH':'','PYTHONDONTWRITEBYTECODE':'1'}
    results=[]
    for script in ['load_datasets.py','validate_package.py']:
        result=subprocess.run([sys.executable,'-B',str(target/'scripts'/script)],cwd=temporary,env=env,capture_output=True,text=True)
        results.append({'script':script,'exit_code':result.returncode,'stdout':result.stdout,'stderr':result.stderr})
    output={'passed':all(r['exit_code']==0 for r in results),'cwd_outside_package':True,'pythonpath_cleared':True,'results':results}
    (parent/'transfer_test.json').write_text(json.dumps(output,indent=2))
    print(json.dumps(output,indent=2));assert output['passed']
