"""Local, normalized image attachments shared by the two assistant views."""
import base64, hashlib, io, re
from pathlib import Path
from PIL import Image, ImageOps
MAX_BYTES=8*1024*1024
MAX_IMAGES=3
class Images:
    def __init__(self,home):
        self.home=Path(home)/"images";self.home.mkdir(parents=True,exist_ok=True)
    def put(self,data,name="첨부 이미지"):
        if not data or len(data)>MAX_BYTES:raise ValueError("이미지는 한 장당 8MB 이하로 첨부해 주세요.")
        try:
            with Image.open(io.BytesIO(data)) as im:
                if im.format not in ("PNG","JPEG","WEBP") or im.width*im.height>25000000:raise ValueError("PNG/JPG/WebP, 최대 2,500만 화소 이미지만 지원합니다.")
                im=ImageOps.exif_transpose(im).convert("RGB");im.thumbnail((1280,1280))
                out=io.BytesIO();im.save(out,format="PNG");raw=out.getvalue();size=list(im.size)
        except (OSError,Image.DecompressionBombError,Image.DecompressionBombWarning) as ex:
            raise ValueError("이미지 파일을 읽을 수 없습니다.") from ex
        token=hashlib.sha256(raw).hexdigest()[:32]
        (self.home/(token+".png")).write_bytes(raw)
        return {"id":token,"name":str(name)[:120],"size":size}
    def upload(self,b):
        try:data=base64.b64decode(b.get("data",""),validate=True)
        except (ValueError,TypeError) as ex:raise ValueError("첨부 파일 데이터가 올바르지 않습니다.") from ex
        return self.put(data,b.get("name","첨부 이미지"))
    def read(self,token):
        if not isinstance(token,str) or not re.fullmatch("[0-9a-f]{32}",token):raise ValueError("첨부 이미지 식별자가 올바르지 않습니다.")
        fp=self.home/(token+".png")
        if not fp.is_file():raise ValueError("첨부 이미지를 찾지 못했습니다.")
        return fp.read_bytes()
    def validate(self,items):
        if not isinstance(items,list) or len(items)>MAX_IMAGES:raise ValueError("한 번에 이미지는 3장까지 확인할 수 있습니다.")
        clean=[]
        for item in items:
            self.read(item.get("id"))
            clean.append({"id":item["id"],"name":str(item.get("name","이미지"))[:120]})
        return clean
    def messages(self,records):
        # Only the three most recent attached images are sent, with their message labels.
        count=0;out=[]
        for m in reversed(records):
            row={"role":m["role"],"content":m["text"]}
            picked=m.get("attachments",[])[:max(0,MAX_IMAGES-count)]
            if picked:
                row["images"]=[base64.b64encode(self.read(x["id"])).decode() for x in picked]
                row["content"]+="\n실제로 첨부된 이미지 순서: "+", ".join(x["name"] for x in picked)
                count+=len(picked)
            out.append(row)
        return list(reversed(out))

