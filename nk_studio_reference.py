"""Actual reference conditioning for the existing Anima base graph."""
import json,re,urllib.request
from pathlib import Path
MODEL='anima_ref_adapter_v2_r64.safetensors'

def server(cfg):return cfg.get('server') if cfg.get('server') not in (None,'','auto') else 'http://127.0.0.1:8188'
def preflight(cfg):
    try:
        with urllib.request.urlopen(server(cfg)+'/object_info',timeout=5) as r:info=json.load(r)
    except Exception as ex:raise ValueError('참조 생성 서버에 연결하지 못했습니다. ComfyUI 상태를 확인해 주세요.') from ex
    if any(n not in info for n in ('AnimaRefAdapter','ExperimentalAnimaRefAdapterControlsLoader','AnimaRefLatent','AnimaRefGuider')):raise ValueError('참조 보조 노드가 준비되지 않았습니다. 참조를 빼고 생성하지 않고 대기합니다.')
    return True

def reference_input(nk,kit,conti,ep,comfy,dry=False):
    mode=conti.get('assistant_reference_mode')
    # style uses the image only when the weak-reference option was chosen for this work.
    if mode=='none' or (mode=='style' and not conti.get('assistant_style_ref')):return None
    refs=conti.get('assistant_refs') or []
    if not refs:return None
    if not isinstance(refs,list) or len(refs)>3 or any(not isinstance(x,str) or not re.fullmatch('[0-9a-f]{32}',x) for x in refs):raise ValueError('Invalid reference image IDs')
    files=[Path(kit)/'_assistant'/'images'/(x+'.png') for x in refs]
    if any(not p.is_file() for p in files):raise ValueError('참조 이미지가 없습니다. 첨부를 확인해 주세요.')
    if dry:return 'studio_reference.png'
    from PIL import Image,ImageOps
    images=[]
    for p in files:
        with Image.open(p) as im:images.append(ImageOps.contain(im.convert('RGB'),(768,1024)))
    height=max(i.height for i in images);width=sum(i.width for i in images)
    sheet=Image.new('RGB',(width,height),'white');x=0
    for im in images:sheet.paste(im,(x,(height-im.height)//2));x+=im.width
    import nk_webtoon as W
    out=Path(W.ep_dir(kit,ep))/'.assistant'/'reference.png';out.parent.mkdir(parents=True,exist_ok=True);sheet.save(out)
    return comfy.upload_input(str(out),'reference.png','nk_studio/'+ep)

def attach(graph,uploaded,conti=None):
    if not uploaded:return graph
    # Optional per-work overrides for tests; defaults are the adapter's recommended values.
    conti=conti or {};strength=float(conti.get('assistant_ref_strength',1.0));ref_guidance=float(conti.get('assistant_ref_guidance',4.5))
    # ref_end<1: the reference shapes the early steps (who), later steps follow the text only (where).
    ref_end=float(conti.get('assistant_ref_end',1.0))
    if not 0.2<=ref_end<=1.0:raise ValueError('참조 강도 설정을 확인해 주세요.')
    if not (0<strength<=1.5 and 1<=ref_guidance<=8):raise ValueError('참조 강도 설정을 확인해 주세요.')
    g=graph;model=g['8']['inputs']['model'];size=g['7']['inputs']
    g['studio_ref_image']={'class_type':'LoadImage','inputs':{'image':uploaded}}
    g['studio_ref_adapter']={'class_type':'ExperimentalAnimaRefAdapterControlsLoader','inputs':{'model':model,'lora_name':MODEL,'strength':strength,'ref_offset_h':1.0}}
    g['studio_ref_latent']={'class_type':'AnimaRefLatent','inputs':{'vae':['3',0],'image':['studio_ref_image',0],'width':size['width'],'height':size['height'],'fill':255}}
    for key in ('8','42'):
        if key not in g:continue
        k=g[key]['inputs'];prefix='studio_'+key
        g[prefix+'_guider']={'class_type':'AnimaRefGuider','inputs':{'model':['studio_ref_adapter',0],'positive':k['positive'],'negative':k['negative'],'cfg':k['cfg'],'ref_guidance':ref_guidance,'correction':'apg','rescale_phi':0.5,'ref_latent':['studio_ref_latent',0]}}
        if ref_end<1.0:g[prefix+'_guider']['inputs'].update(ref_start=0.0,ref_end=ref_end,outside='no reference')
        g[prefix+'_noise']={'class_type':'RandomNoise','inputs':{'noise_seed':k['seed']}}
        g[prefix+'_sampler']={'class_type':'KSamplerSelect','inputs':{'sampler_name':k['sampler_name']}}
        g[prefix+'_sigmas']={'class_type':'BasicScheduler','inputs':{'model':['studio_ref_adapter',0],'scheduler':k['scheduler'],'steps':k['steps'],'denoise':k['denoise']}}
        g[key]={'class_type':'SamplerCustomAdvanced','inputs':{'noise':[prefix+'_noise',0],'guider':[prefix+'_guider',0],'sampler':[prefix+'_sampler',0],'sigmas':[prefix+'_sigmas',0],'latent_image':k['latent_image']}}
    return g
