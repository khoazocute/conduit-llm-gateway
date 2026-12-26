import json, sys
sys.path.insert(0, sys.argv[1]); sys.stdout.reconfigure(encoding='utf-8')
import tiktoken
from chunking import chunk_structure, normalize
from chunk_context import chunk_prefix, document_title, index_text
enc = tiktoken.get_encoding('cl100k_base'); base = sys.argv[2]; PRICE = 0.02 / 1e6
tot = [0, 0]
for ds in ['qasper', 'conditionalqa', 'mlqa']:
    files = json.load(open(f'{base}/{ds}/files.json', encoding='utf-8'))
    n = plain = ctx = 0; maxc = 0
    for fn in files:
        text = normalize(open(f'{base}/{ds}/upload/{fn}', encoding='utf-8').read())
        title = document_title(fn, text)
        for c in chunk_structure(text, size=500, min_size=200):
            p = chunk_prefix(title, c.metadata['heading_path'])
            a = len(enc.encode(c.text)); b = len(enc.encode(index_text(p, c.text)))
            n += 1; plain += a; ctx += b; maxc = max(maxc, b)
    tot[0] += plain; tot[1] += ctx
    print(f'{ds:14s} files={len(files):4d} chunks={n:6d} plain_tokens={plain:9,d} (${plain*PRICE:.4f})  prefixed_tokens={ctx:9,d} (${ctx*PRICE:.4f})  max_chunk_tokens={maxc}')
print(f'TOTAL plain={tot[0]:,} (${tot[0]*PRICE:.4f})  prefixed={tot[1]:,} (${tot[1]*PRICE:.4f})  both=${(tot[0]+tot[1])*PRICE:.4f}')
