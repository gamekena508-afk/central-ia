"""Frozen V03 acoustic features; extracted from V2 benchmark."""
import numpy as np

def features(x,sr):
    x=np.asarray(x,dtype=np.float32)
    if x.ndim!=1 or len(x)<int(sr*.3) or not np.isfinite(x).all() or sr<=0: raise ValueError('invalid_audio')
    dur=len(x)/sr; z=np.interp(np.arange(max(1,int(dur*16000)),dtype=np.int64)*sr/16000,np.arange(len(x),dtype=np.int64),x)
    if len(z)<640:z=np.pad(z,(0,640-len(z)))
    fr=np.lib.stride_tricks.sliding_window_view(z,640)[::320]
    rms=np.sqrt(np.mean(fr**2,axis=1)); active=rms>max(.002,float(rms.max())*.08)
    a=fr[active] if active.any() else fr
    a=a-a.mean(1,keepdims=True)
    spec=np.abs(np.fft.rfft(a*np.hanning(640)))**2
    fq=np.fft.rfftfreq(640,1/16000); tot=spec.sum(1)+1e-12
    ac=np.fft.irfft(np.abs(np.fft.rfft(a,n=2048))**2,n=2048)[:,:640]
    lag=np.argmax(ac[:,32:200],axis=1)+32; conf=ac[np.arange(len(a)),lag]/(ac[:,0]+1e-12)
    pitch=16000/lag[conf>.45]; pitch=pitch if len(pitch) else np.array([0.])
    # log spectral bands + low-order cepstra, temporal variation and pitch
    edges=np.geomspace(80,7800,25); bands=np.stack([spec[:,(fq>=lo)&(fq<hi)].sum(1) for lo,hi in zip(edges[:-1],edges[1:])],axis=1)
    lb=np.log(bands+1e-9); lb-=lb.mean(1,keepdims=True)
    cep=lb@np.cos(np.pi/24*(np.arange(24)[:,None]+.5)*np.arange(1,13)[None,:])
    centroid=(spec*fq).sum(1)/tot
    return np.r_[dur,np.mean(active),np.mean(rms),np.std(rms),np.quantile(rms,.9),np.max(np.abs(x)),np.mean(np.abs(x)>=.999),np.mean(x),np.mean(centroid),np.std(centroid),np.mean(spec[:,fq<100].sum(1)/tot),np.mean(spec[:,fq>4000].sum(1)/tot),np.median(pitch),np.std(pitch),np.mean(conf>.45),np.mean(np.abs(np.diff(a,axis=1))),np.quantile(pitch,[.1,.9]),cep.mean(0),cep.std(0),lb.mean(0)]
