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

    