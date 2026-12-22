"""Pilot only. python -m tests.train_ludb LUDB.zip scientific_root. No holdout inputs."""
import re,sys,zipfile
from pathlib import Path
import numpy as np
import torch
from .validate_qt import annotation
from ecg.scientific import joung_net,standardize_500


def training_set(z):
    for name in sorted(z.namelist()):
        if not re.search(r'/data/\d+\.hea$',name) or int(Path(name).stem)%5:continue
        head=z.read(name).decode('latin1').splitlines()
        assert int(head[0].split()[2])==500
        raw=np.frombuffer(z.read(name[:-4]+'.dat'),dtype='<i2').reshape(-1,12)
        for j,h in enumerate(head[1:13]):
            events=list(annotation(z.read(name[:-4]+'.'+h.split()[-1].lower())))
            if not events:continue
            lab=np.full(len(raw),-100,dtype=np.int64)
            lab[events[0][0]:events[-1][0]+1]=3
            for i,(x,k) in enumerate(events[1:-1],1):
                if events[i-1][1]!=39 or events[i+1][1]!=40:continue
                lab[events[i-1][0]:events[i+1][0]+1]={24:0,1:1,27:2}.get(k,-100)
            yield standardize_500(raw[:,j].astype(float)),lab


def train(archive,root,epochs=10):
    torch.set_num_threads(3)
    torch.manual_seed(1512)
    model=joung_net(root)
    with zipfile.ZipFile(archive) as z:
        data=[torch.from_numpy(np.stack(a)) for a in zip(*training_set(z))]
    data=torch.utils.data.TensorDataset(*data)
    loader=torch.utils.data.DataLoader(data,batch_size=16,shuffle=True)
    opt=torch.optim.AdamW(model.parameters(),lr=.003)
    loss_fn=torch.nn.CrossEntropyLoss(weight=torch.tensor([2.,1.7,1.2,1.]))
    for epoch in range(epochs):
        losses=[]
        for x,y in loader:
            opt.zero_grad()
            pred=model(x[:,None,:])
            loss=loss_fn(pred,y)
            loss.backward()
            opt.step()
            losses.append(loss.item())
        print(epoch+1,len(data),float(np.mean(losses)),flush=True)
        torch.save(model.state_dict(),Path(root)/'pilot.pt')


if __name__=='__main__':train(*sys.argv[1:3])
