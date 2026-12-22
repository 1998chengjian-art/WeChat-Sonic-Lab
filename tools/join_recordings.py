"""Combine whole native, silent Studio recordings. No demo overlay, no inserted steps."""
import argparse
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from fit_video import RECORDINGS, ROOT, binaries, export, inspect


def recording(code, root=ROOT/'private'/'recordings'):
    if not re.fullmatch(r'[1-5]-[1-9][0-9]{0,8}',code):
        raise ValueError('请按 套件号-报告号 指定取自真实报告的录像。')
    path=root/('studio-'+code+'.webm')
    if not path.is_file() or path.is_symlink() or path.stat().st_size==0:
        raise ValueError('未找到完整原片 '+code)
    return path


def native_format(probe, path):
    raw=subprocess.check_output([probe,'-v','error','-protocol_whitelist','file',
        '-show_entries','stream=codec_type,codec_name,width,height,pix_fmt','-of','json',str(path)],timeout=30)
    tracks=json.loads(raw)['streams']
    if (len(tracks)!=1 or tracks[0]['codec_type']!='video'
            or (tracks[0]['width'],tracks[0]['height']) not in {(1920,1080),(1500,864)}):
        raise ValueError('仅接受 1920 × 1080 或 1500 × 864 的单轨无声实录。')
    return tracks[0]


def combine(codes):
    if not codes or len(codes)!=len(set(codes)):
        raise ValueError('请选择需要合并的原片，报告不可重复。')
    clips=[recording(c) for c in codes]
    RECORDINGS.mkdir(exist_ok=True,mode=0o700)
    folder=Path(tempfile.mkdtemp(dir=RECORDINGS,prefix='Sonic-'))
    with binaries() as (fm,probe):
        formats=[native_format(probe,c) for c in clips]
        if any(f!=formats[0] for f in formats):
            raise ValueError('原片格式不一致。')
        durations=[inspect(probe,c) for c in clips]
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            names=[]
            for n,path in enumerate(clips):
                item=Path(temp)/f'part{n}.webm'
                os.link(path,item)
                names.append("file '"+item.name+"'")
            manifest=Path(temp)/'sequence.txt'
            manifest.write_text('\n'.join(names)+'\n')
            movie=folder/'original.webm'
            subprocess.run([fm,'-nostdin','-v','error','-n','-xerror','-protocol_whitelist','file',
                            '-f','concat','-safe','1','-i',str(manifest),'-map','0:v:0','-an',
                            '-c','copy',str(movie)],check=True)
        if abs(inspect(probe,movie)-sum(durations))>Decimal('0.2')*len(clips):
            raise ValueError('合并后的实际时长和各段时长总和不符。')
        output=export(movie,fm,probe)
        actual=inspect(probe,output,exported=True)
        rate=sum(durations)/actual
        elapsed=Decimal(0)
        lines=['套件-报告\t原片起点(秒)\t导出起点(秒)\t原片时长(秒)']
        for code,duration in zip(codes,durations):
            lines.append(f'{code}\t{elapsed:.2f}\t{elapsed/rate:.2f}\t{duration:.2f}')
            elapsed+=duration
        (output.parent/'章节.tsv').write_text('\n'.join(lines)+'\n')
        return output


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports',nargs='+',help='例如 1-38，按演示顺序填写')
    print(combine(parser.parse_args().reports))
