import hashlib
import math 
import re

EMBEDDING_DIM = 64
_TOKEN_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")

def embed_text(text: str , dim :int = EMBEDDING_DIM)->list[float]:

    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        raise ValueError("text must contain letters")
    
    features = list(tokens)
    features.extend(f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens)-1))

    vec = [0.0]*dim
    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"),digest_size=8).digest()
        raw = int.from_bytes(digest,"little")
        idx = raw%dim
        sign = 1.0 if((raw>>8)&1)==0 else -1.0
        vec[idx]+=sign
    
    norm = math.sqrt(sum(v*v for v in vec))
    if norm == 0.0:
        raise ValueError("can not compute non 0 embedding vector")
    return [v/norm for v in vec]
