import numpy as np, wave, sys, json
DURS=json.load(open(sys.argv[1])); IDX=int(sys.argv[2]); OUTW=sys.argv[3]
SR=44100; T=sum(DURS)
n=int(SR*T); t=np.arange(n)/SR; out=np.zeros(n)
bpm=[104,110,116,98,120][IDX%5]; beat=60/bpm
def env(len_s,dec): x=np.arange(int(SR*len_s))/SR; return np.exp(-x*dec)
# kick
k_len=0.35; kx=np.arange(int(SR*k_len))/SR
kick=np.sin(2*np.pi*(50*kx+60*(1-np.exp(-kx*30))/30*30/ (2*np.pi)*0+ 0))  # placeholder
f=55+90*np.exp(-kx*35); ph=2*np.pi*np.cumsum(f)/SR; kick=np.sin(ph)*np.exp(-kx*9)
rng=np.random.default_rng(1)
hat=rng.standard_normal(int(SR*0.05))*env(0.05,90); hat=np.diff(hat,prepend=0)
chords=[[57,60,64],[53,57,60],[48,52,55],[55,59,62]]
TR=[0,2,-2,3,-3][IDX%5]; chords=[[m+TR for m in c] for c in chords]
def mtof(m): return 440*2**((m-69)/12)
b=0
while b*beat<T:
    s=int(b*beat*SR)
    if s+len(kick)<n: out[s:s+len(kick)]+=0.55*kick
    hs=int((b+0.5)*beat*SR)
    if hs+len(hat)<n: out[hs:hs+len(hat)]+=0.12*hat
    b+=1
bar=4*beat; i=0
while i*bar<T:
    s=int(i*bar*SR); L=min(int(bar*SR),n-s); x=np.arange(L)/SR
    e=np.minimum(1,x/0.05)*np.exp(-x*0.6)
    for m in chords[i%4]:
        out[s:s+L]+=0.06*e*(np.sin(2*np.pi*mtof(m)*x)+0.3*np.sin(2*np.pi*mtof(m+12)*x))
    # pluck arpeggio
    for j in range(8):
        ps=s+int(j*beat/2*SR); pl=int(0.3*SR)
        if ps+pl<n:
            px=np.arange(pl)/SR; m=chords[i%4][j%3]+12
            out[ps:ps+pl]+=0.05*np.sin(2*np.pi*mtof(m)*px)*np.exp(-px*12)
    i+=1
# pop + whoosh at scene starts
for st in np.cumsum([0]+DURS[:-1]):
    s=int(st*SR); L=int(0.12*SR); x=np.arange(L)/SR
    if s+L<n: out[s:s+L]+=0.35*np.sin(2*np.pi*(900-3000*x)*x)*np.exp(-x*40)
out=out/np.max(np.abs(out))*0.8
fade=int(SR*1.0); out[-fade:]*=np.linspace(1,0,fade)
d=(out*32767).astype(np.int16); d=np.stack([d,d],1)
w=wave.open(OUTW,'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(d.tobytes()); w.close()
