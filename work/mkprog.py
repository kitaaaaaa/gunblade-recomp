import sys
def l32w(e,o):
    e=open(e,'rb').read();o=open(o,'rb').read();out=bytearray(len(e)*2)
    for i in range(0,len(e),2):
        out[i*2:i*2+2]=e[i:i+2];out[i*2+2:i*2+4]=o[i:i+2]
    return out
d=sys.argv[1]
open(sys.argv[4],'wb').write(l32w(d+'/'+sys.argv[2],d+'/'+sys.argv[3]))
