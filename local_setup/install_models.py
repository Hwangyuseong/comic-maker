import concurrent.futures, hashlib, json, time, urllib.request
from pathlib import Path
ROOT=Path('C:/AI/ComfyUI/models')
OUT=Path(__file__).resolve().parent
SPECS={
'circlestone-labs/Anima':('f973fc41ec7545364ac9776c2440285f43ff2a30',{'anima-base-v1.0.safetensors':'diffusion_models','qwen_3_06b_base.safetensors':'text_encoders','qwen_image_vae.safetensors':'vae'}),
'Comfy-Org/Anima-LLLite':('5b79999eead3359a3b888af05ae868d5abed34a2',{'anima-lllite-depth-1.safetensors':'model_patches','anima-lllite-any-test-like-v2.safetensors':'model_patches'}),
'Comfy-Org/sam3.1':('7bb8374780a725b4353ed31f3a9395c9742b5621',{'sam3.1_multiplex_fp16.safetensors':'checkpoints'})}
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(8*1024*1024),b''): h.update(block)
    return h.hexdigest()
def get(item):
    target=Path(item['destination']); target.parent.mkdir(parents=True,exist_ok=True)
    expected=item['sha256']
    if target.exists():
        if target.stat().st_size==item['size'] and sha(target)==expected:
            print('VERIFIED existing '+target.name,flush=True); return item
        raise RuntimeError('Existing destination differs; refusing overwrite: '+str(target))
    part=target.with_suffix(target.suffix+'.part')
    for attempt in range(3):
        offset=part.stat().st_size if part.exists() else 0
        if offset==item['size']: break
        try:
            req=urllib.request.Request(item['url'],headers={'Range':f'bytes={offset}-'} if offset else {})
            with urllib.request.urlopen(req,timeout=90) as response:
                mode='ab' if offset and response.status==206 else 'wb'
                with part.open(mode) as f:
                    last=time.monotonic()
                    while True:
                        b=response.read(4*1024*1024)
                        if not b: break
                        f.write(b)
                        if time.monotonic()-last>=15:
                            print(f'DOWNLOAD {target.name}: {f.tell()/item["size"]:.0%}',flush=True); last=time.monotonic()
            if part.stat().st_size!=item['size']: raise RuntimeError('Incomplete download')
            break
        except Exception as e:
            print(f'RETRY {target.name}: {type(e).__name__}: {e}',flush=True)
            if attempt==2: raise
    if sha(part)!=expected: raise RuntimeError('SHA256 mismatch: '+str(part))
    part.replace(target)
    print('VERIFIED '+target.name,flush=True)
    return item
items=[]
for repo,(revision,names) in SPECS.items():
    with urllib.request.urlopen(f'https://huggingface.co/api/models/{repo}/revision/{revision}?blobs=true',timeout=30) as response: meta=json.load(response)
    for f in meta['siblings']:
        name=Path(f['rfilename']).name
        if name in names:
            items.append({'repo':repo,'revision':revision,'file':f['rfilename'],'size':f['size'],'sha256':f['lfs']['sha256'],'url':f'https://huggingface.co/{repo}/resolve/{revision}/'+f['rfilename'],'destination':str(ROOT/names[name]/name)})
assert len(items)==6
(OUT/'models-manifest.json').write_text(json.dumps(items,ensure_ascii=False,indent=2),encoding='utf-8')
print('Total bytes: '+str(sum(i['size'] for i in items)),flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    verified=list(pool.map(get,items))
(OUT/'models-verified.json').write_text(json.dumps(verified,ensure_ascii=False,indent=2),encoding='utf-8')
print('COMPLETE: all 6 models verified',flush=True)
