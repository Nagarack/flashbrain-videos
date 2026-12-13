import numpy as np, wave, sys, json
DURS=json.load(open(sys.argv[1])); IDX=int(sys.argv[2]); OUTW=sys.argv[3]; MODE=sys.argv[4] if len(sys.argv)>4 else 'pop'

def dark():
    SR=44100; T=sum(DURS); n=int(SR*T); t=np.arange(n)/SR; out=np.zeros(n)
    rng=np.random.default_rng(IDX+11)
    root=[41.2,43.65,38.89,46.25,36.71][IDX%5]  # E1..D1-ish drones
    lfo=0.5+0.5*np.sin(2*np.pi*0.07*t)
    for mult,amp in ((1,0.30),(1.5,0.14),(2.0,0.10),(2.996,0.05)):
        out+=amp*np.sin(2*np.pi*root*mult*t+0.3*np.sin(2*np.pi*0.11*t*mult))*(0.6+0.4*lfo)
    # filtered noise wind
    wnd=rng.standard_normal(n); k=np.ones(400)/400; wnd=np.convolve(wnd,k,'same')
    out+=wnd*3.0*(0.5+0.5*np.sin(2*np.pi*0.05*t+1))
    # heartbeat lub-dub every ~1.1 s
    hb=1.1; hx=np.arange(int(SR*0.18))/SR
    thump=np.sin(2*np.pi*(48+40*np.exp(-hx*30))*hx)*np.exp(-hx*22)
    b=0.0
    while b<T:
        for off,a in ((0,0.55),(0.24,0.35)):
            s=int((b+off)*SR)
            if s+len(thump)<n: out[s:s+len(thump)]+=a*thump
        b+=hb
    # eerie high tone with vibrato, fading in and out
    eer=np.sin(2*np.pi*(root*24)*t+4*np.sin(2*np.pi*5.5*t))*0.035*np.clip(np.sin(2*np.pi*t/23.0),0,1)**2
    out+=eer
    # low boom at scene starts
    for st in np.cumsum([0]+DURS[:-1]):
        s=int(st*SR); L=int(0.9*SR); x=np.arange(L)/SR
        if s+L<n: out[s:s+L]+=0.45*np.sin(2*np.pi*(38+30*np.exp(-x*8))*x)*np.exp(-x*4)
    out=out/np.max(np.abs(out))*0.8
    fi=int(SR*1.5); out[:fi]*=np.linspace(0,1,fi); fade=int(SR*1.5); out[-fade:]*=np.linspace(1,0,fade)
    d=(out*32767).astype(np.int16); d=np.stack([d,d],1)
    w=wave.open(OUTW,'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(d.tobytes()); w.close()
    sys.exit(0)
if MODE=='dark': dark()

def energy():
    """Original high-energy beat (phonk/trap flavour): 808 kick+bass, claps, rolling hats, cowbell-like lead."""
    SR=44100; T=sum(DURS); n=int(SR*T); out=np.zeros(n)
    rng=np.random.default_rng(IDX+101)
    bpm=[140,145,150,138,148][IDX%5]; beat=60/bpm; step=beat/4
    root=[43.65,41.2,46.25,38.89,49.0][IDX%5]  # F1, E1, F#1, D#1, G1
    scale=[0,3,5,7,10,12,15]
    def env(L,a,d): x=np.arange(L)/SR; return np.minimum(1,x/max(a,1e-4))*np.exp(-x/d)
    def add(sig,t0,g=1.0):
        s=int(t0*SR); e=min(n,s+len(sig))
        if s<n: out[s:e]+=g*sig[:e-s]
    L808=int(SR*0.55); x=np.arange(L808)/SR
    def b808(f): return np.tanh(2.2*np.sin(2*np.pi*(f+f*1.5*np.exp(-x*35))*x))*np.exp(-x*3.2)
    Lk=int(SR*0.25); xk=np.arange(Lk)/SR; kick=np.sin(2*np.pi*(55+120*np.exp(-xk*40))*xk)*np.exp(-xk*12)
    Lc=int(SR*0.18); clap=rng.standard_normal(Lc)*env(Lc,0.001,0.04); clap=np.convolve(clap,np.ones(8)/8,'same')
    Lh=int(SR*0.04); hat=rng.standard_normal(Lh)*env(Lh,0.0005,0.008); hat=hat-np.convolve(hat,np.ones(6)/6,'same')
    Lb=int(SR*0.22); xb=np.arange(Lb)/SR
    def bell(f): return (np.sign(np.sin(2*np.pi*f*xb))*0.6+np.sin(2*np.pi*f*1.5*xb)*0.4)*np.exp(-xb*14)
    bass_pat=[0,None,None,0,None,None,3,None,0,None,None,5,None,3,None,None]
    lead=[scale[i] for i in rng.integers(0,len(scale),16)]
    lead_on=rng.random(16)<0.45
    nbar=int(T/(beat*4))+2
    for b in range(nbar):
        t0=b*beat*4
        sec=(b//4)%4
        for k in range(16):
            tk=t0+k*step
            if k%4==0: add(kick,tk,0.55)
            if bass_pat[k] is not None and sec!=3: add(b808(root*2**(bass_pat[k]/12)),tk,0.5)
            if k in (4,12): add(clap,tk,0.35)
            roll = sec>=2 and k>=12
            if k%2==0 or roll:
                add(hat,tk,0.12)
                if roll: add(hat,tk+step/2,0.08)
            if lead_on[k] and sec>=1: add(bell(root*8*2**(lead[k]/12)),tk,0.10)
    # riser into each scene
    for st in np.cumsum([0]+DURS[:-1])[1:]:
        L=int(0.5*SR); s=int(st*SR)-L
        if s>0: out[s:s+L]+=rng.standard_normal(L)*np.linspace(0,0.12,L)
    out=np.tanh(out*1.3); out=out/np.max(np.abs(out))*0.8
    fi=int(SR*0.4); out[:fi]*=np.linspace(0,1,fi); fade=int(SR*1.5); out[-fade:]*=np.linspace(1,0,fade)
    d=(out*32767).astype(np.int16); d=np.stack([d,d],1)
    w=wave.open(OUTW,'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(d.tobytes()); w.close()
    sys.exit(0)
if MODE=='energy': energy()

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
