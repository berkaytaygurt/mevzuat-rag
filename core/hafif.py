"""Aramanin az RAM kullanan hali.

NEDEN

PROVIDER=raf iken 26B model 3 GB RAM kullaniyor. Arama tarafi ise uc
buyuk seyi butunuyle bellege aciyordu (olculdu, 275 bin madde):

    vektorler (float32)          1,05 GB
    madde kayitlari (dict)       1,45 GB
    BM25 (madde basina bir dict) 1,49 GB

Ikisi birlikteyken bilgisayarda 0,4 GB bos kaliyordu.

NE YAPILIYOR

    vektorler  -> int8. Siralama icin yeterli; parca parca float32'ye
                  acilip carpiliyor.
    kayitlar   -> diskte satir satir JSON. Bellekte yalnizca her satirin
                  yeri ve suzmede kullanilan alanlar (kanun no, madde no,
                  mulga) duruyor; madde istendiginde okunuyor.
    BM25       -> puanlar onceden hesaplanip sozcuk basina dizildi.
                  Puanlar rank_bm25 ile AYNI, arama daha hizli.

Hazir dosyalar data/index/hafif altinda. Kaynak indeks degisirse
kendiliginden yeniden uretilir.
"""
from __future__ import annotations

import json
import logging
import pickle
from collections.abc import Sequence
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

SURUM = 1
_PARCA = 16384


def _damga(indeks: Path) -> dict:
    """Kaynak dosyalarin boyu ve zamani: degistiyse hafif kopya eskimistir."""
    d = {"surum": SURUM}
    for ad in ("vektorler.npy", "kayitlar.json", "bm25.pkl"):
        s = (indeks / ad).stat()
        d[ad] = [s.st_size, int(s.st_mtime)]
    return d


def guncel_mi(indeks: Path) -> bool:
    try:
        return json.loads((indeks / "hafif" / "damga.json").read_text()) == _damga(indeks)
    except (OSError, ValueError):
        return False


def kur(indeks: Path) -> Path:
    """Buyuk indeksten hafif kopyayi uretir. Bir kez calisir, ~1 dakika."""
    h = indeks / "hafif"
    h.mkdir(exist_ok=True)
    (h / "damga.json").unlink(missing_ok=True)      # yarida kalirsa guncel sayilmasin
    damga = _damga(indeks)

    v = np.load(indeks / "vektorler.npy", mmap_mode="r")
    olcek = np.zeros(v.shape[1], dtype=np.float32)
    for i in range(0, len(v), _PARCA):
        olcek = np.maximum(olcek, np.abs(v[i:i + _PARCA]).max(axis=0))
    olcek = np.where(olcek > 0, olcek / 127, 1).astype(np.float32)
    q = np.lib.format.open_memmap(h / "vektorler8.npy", mode="w+",
                                  dtype=np.int8, shape=v.shape)
    for i in range(0, len(v), _PARCA):
        q[i:i + _PARCA] = np.rint(v[i:i + _PARCA] / olcek)
    q.flush()
    np.save(h / "olcek.npy", olcek)
    n = len(v)
    del v, q

    kayitlar = json.loads((indeks / "kayitlar.json").read_text(encoding="utf-8"))
    if len(kayitlar) != n:
        raise ValueError(f"kayit ({len(kayitlar)}) ve vektor ({n}) sayisi farkli")
    yer = np.zeros(n + 1, dtype=np.int64)
    with open(h / "kayitlar.jsonl", "wb") as f:
        for i, k in enumerate(kayitlar):
            f.write(json.dumps(k, ensure_ascii=False).encode() + b"\n")
            yer[i + 1] = f.tell()
    np.save(h / "yer.npy", yer)
    np.savez(h / "alanlar.npz",
             mevzuat_no=np.array([str(k.get("mevzuat_no", "")) for k in kayitlar]),
             madde_no=np.array([str(k.get("madde_no", "")) for k in kayitlar]),
             mulga=np.array([bool(k.get("mulga")) for k in kayitlar]))
    del kayitlar

    with open(indeks / "bm25.pkl", "rb") as f:
        d = pickle.load(f)
    b = d["bm25"]
    if len(b.doc_freqs) != n:
        raise ValueError("BM25 indeksi kulliyatla uyusmuyor; "
                         "'python cli.py bm25' ile yeniden kurun")
    sozluk = {w: i for i, w in enumerate(b.idf)}
    idf = np.fromiter(b.idf.values(), dtype=np.float64, count=len(sozluk))
    adet = np.fromiter(map(len, b.doc_freqs), dtype=np.int64, count=n)
    toplam = int(adet.sum())
    soz = np.empty(toplam, dtype=np.int32)
    tf = np.empty(toplam, dtype=np.float32)
    j = 0
    for frek in b.doc_freqs:
        m = len(frek)
        soz[j:j + m] = [sozluk[w] for w in frek]
        tf[j:j + m] = list(frek.values())
        j += m
    belge = np.repeat(np.arange(n, dtype=np.int32), adet)
    uzunluk = np.asarray(b.doc_len, dtype=np.float64)
    payda = b.k1 * (1 - b.b + b.b * uzunluk / b.avgdl)
    puan = (idf[soz] * tf * (b.k1 + 1) / (tf + payda[belge])).astype(np.float32)
    del b, d, tf
    sira = np.argsort(soz, kind="stable")
    np.save(h / "bm25_belge.npy", belge[sira])
    np.save(h / "bm25_puan.npy", puan[sira])
    np.save(h / "bm25_bas.npy", np.concatenate(
        [[0], np.cumsum(np.bincount(soz, minlength=len(sozluk)))]))
    (h / "sozluk.json").write_text(json.dumps(list(sozluk), ensure_ascii=False),
                                   encoding="utf-8")
    (h / "damga.json").write_text(json.dumps(damga))
    log.info("hafif indeks kuruldu: %d madde, %d sozcuk", n, len(sozluk))
    return h


def hazirla(indeks: Path) -> Path:
    return indeks / "hafif" if guncel_mi(indeks) else kur(indeks)


class DiskKayitlar(Sequence):
    """Liste gibi davranan ama maddeleri diskten okuyan kayitlar."""

    def __init__(self, h: Path):
        self._yer = np.load(h / "yer.npy")
        a = np.load(h / "alanlar.npz")
        self.mevzuat_no, self.madde_no, self.mulga = (
            a["mevzuat_no"].astype("S"), np.char.encode(a["madde_no"], "utf-8"),
            a["mulga"])
        self._yol = h / "kayitlar.jsonl"
        self._f = open(self._yol, "rb")

    def __len__(self) -> int:
        return len(self._yer) - 1

    def __getitem__(self, i):
        if isinstance(i, slice):
            return [self[j] for j in range(*i.indices(len(self)))]
        i = int(i)
        if i < 0:
            i += len(self)
        if not 0 <= i < len(self):
            raise IndexError(i)
        import os
        bas, son = int(self._yer[i]), int(self._yer[i + 1])
        if hasattr(os, "pread"):
            return json.loads(os.pread(self._f.fileno(), son - bas, bas))
        with open(self._yol, "rb") as f:        # sunucu cok is parcacikli
            f.seek(bas)
            return json.loads(f.read(son - bas))

    def __iter__(self):
        with open(self._yol, "rb") as f:
            for satir in f:
                yield json.loads(satir)

    def madde_bul(self, mevzuat_no: str, madde_no: str, limit: int) -> list[dict]:
        """Kanun ve madde numarasiyla dogrudan erisim, butun listeyi gezmeden."""
        uy = np.flatnonzero((self.mevzuat_no == mevzuat_no.encode())
                            & (self.madde_no == madde_no.encode()))
        return [self[i] for i in uy[:limit]]


class HafifVektor:
    """int8 vektorler; `@` ile float32 matris gibi kullanilir."""

    def __init__(self, h: Path):
        self._v = np.load(h / "vektorler8.npy")
        self._olcek = np.load(h / "olcek.npy")

    def __len__(self) -> int:
        return len(self._v)

    def __matmul__(self, q: np.ndarray) -> np.ndarray:
        q = (np.asarray(q, dtype=np.float32) * self._olcek)
        return np.concatenate([self._v[i:i + _PARCA].astype(np.float32) @ q
                               for i in range(0, len(self._v), _PARCA)])


class HafifBM25:
    """rank_bm25.BM25Okapi.get_scores ile ayni puanlar."""

    def __init__(self, h: Path):
        self._no = {w: i for i, w in enumerate(
            json.loads((h / "sozluk.json").read_text(encoding="utf-8")))}
        self._bas = np.load(h / "bm25_bas.npy")
        self._belge = np.load(h / "bm25_belge.npy", mmap_mode="r")
        self._puan = np.load(h / "bm25_puan.npy", mmap_mode="r")
        self.n = len(np.load(h / "yer.npy", mmap_mode="r")) - 1

    def get_scores(self, sozcukler: list[str]) -> np.ndarray:
        s = np.zeros(self.n, dtype=np.float32)
        for w in sozcukler:
            i = self._no.get(w)
            if i is not None:
                a, b = self._bas[i], self._bas[i + 1]
                s[self._belge[a:b]] += self._puan[a:b]   # bir belge bir kez gecer
        return s
