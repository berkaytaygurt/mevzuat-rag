"""PROVIDER=raf: her cagri bu bilgisayardaki 26B'ye gitmeli, disariya degil."""
from __future__ import annotations

import io
import json
import urllib.request

import pytest

import config
from core.generate import Generator, ModelYuklenemedi
from core.retrieve import Retriever


def _patla(*a, **k):
    raise AssertionError("PROVIDER=raf iken baska saglayici cagrildi")


def test_raf_ne_gemini_ne_eski_yerel_modeli_cagirir(monkeypatch):
    u = Generator(provider="raf")
    monkeypatch.setattr(u, "_gemini", _patla)
    monkeypatch.setattr(u, "_local", _patla)
    monkeypatch.setattr(u, "_raf", lambda *a, **k: "raf cevabi")
    assert u.kisa("soru") == "raf cevabi"
    madde = {"mevzuat_adi": "İş Kanunu", "madde_no": "17", "metin": "x"}
    assert u.cevapla("soru", [madde]).startswith("raf cevabi")


@pytest.mark.parametrize("adres", [
    "http://192.168.1.5:8801", "https://ornek.com", "http://127.0.0.1.ornek.com",
    "http://localhost@ornek.com:8801"])
def test_adres_baska_bilgisayarsa_istek_gonderilmez(monkeypatch, adres):
    monkeypatch.setattr(config, "RAF_URL", adres)
    monkeypatch.setattr(urllib.request, "build_opener", _patla)
    with pytest.raises(ModelYuklenemedi):
        Generator(provider="raf").kisa("gizli belge")


def test_istek_bicimi_ve_cevap(monkeypatch):
    gorulen = {}

    class Acici:
        def open(self, istek, timeout):
            gorulen["adres"], gorulen["veri"] = istek.full_url, json.loads(istek.data)
            return io.BytesIO(json.dumps(
                {"choices": [{"message": {"content": "tamam"}}]}).encode())

    monkeypatch.setattr(urllib.request, "build_opener", lambda *a: Acici())
    monkeypatch.setattr(config, "RAF_URL", "http://127.0.0.1:8801/")
    assert Generator(provider="raf").kisa("soru", sistem="kural", max_token=77) == "tamam"
    assert gorulen["adres"] == "http://127.0.0.1:8801/v1/chat/completions"
    assert gorulen["veri"]["max_tokens"] == 77
    assert gorulen["veri"]["messages"][0]["content"] == "kural"


def test_raf_kapaliysa_anlasilir_hata(monkeypatch):
    monkeypatch.setattr(config, "RAF_URL", "http://127.0.0.1:9")
    with pytest.raises(ModelYuklenemedi, match="Raf acik degil"):
        Generator(provider="raf").kisa("soru")


def test_meseleler_sirayla_dizilir(monkeypatch):
    """Her meselenin ilk maddesi, birinci meselenin ikinci maddesinden once."""
    r = Retriever.__new__(Retriever)
    r._genisletici, r._olay = type("G", (), {"uretici": None})(), ""
    monkeypatch.setattr("core.hyde.varsayimsal_hukum", lambda m, u: "")
    monkeypatch.setattr(r, "_ara_bir_kez", lambda m, *a, **k: [
        {"chunk_id": c} for c in {"A": ["a1", "ortak", "a3"], "B": ["b1", "ortak"]}[m]])
    s = r._mesele_sirayla(["A", "B"], 4, None, True)
    assert [k["chunk_id"] for k in s] == ["a1", "b1", "ortak", "a3"]


def test_kisa_cumleli_olay_da_meselelere_ayrilir(monkeypatch):
    r = Retriever.__new__(Retriever)
    r._genisletici = type("G", (), {"uretici": None})()
    monkeypatch.setattr(config, "MESELE_HYDE", True)
    monkeypatch.setattr("core.mesele.meseleleri_ayir", lambda s, u: ["m1", "m2"])
    monkeypatch.setattr(r, "_mesele_sirayla", lambda m, *a, **k: m)
    olay = "Müvekkil 8 yıldır çalışmaktadır. İşveren savunma almadan feshetmiştir."
    assert r._mesele_araması(olay, 5, None, True) == ["m1", "m2"]
    assert r._mesele_araması("kira artışı en fazla ne kadar olur?", 5, None, True) is None


def test_kuruma_ozel_yonetmelik_soru_anmadikca_geride():
    from core.retrieve import _konu_kokleri, _tur_agirligi

    botas = {"mevzuat_tur": "Cumhurbaskanligi Yonetmeligi", "mevzuat_adi":
             "BOTAŞ BORU HATLARI İLE PETROL TAŞIMA A.Ş. GENEL MÜDÜRLÜĞÜ KAPSAM DIŞI PERSONEL YÖNETMELİĞİ"}
    agirlik = lambda soru: _tur_agirligi(botas, _konu_kokleri(soru))
    assert agirlik("ihbar tazminatım kaç haftalık olur") == config.KURUM_AGIRLIK
    assert agirlik("botaş personelinin ihbar süresi") == 1.0
    assert _tur_agirligi({"mevzuat_tur": "Kanun", "mevzuat_adi": "İŞ KANUNU"}, set()) == 1.0


def test_hafif_indeks_buyuguyle_ayni_sonucu_verir(tmp_path):
    import pickle

    import numpy as np
    from rank_bm25 import BM25Okapi

    from core import hafif
    from core.vektor import VektorDeposu

    metinler = ["kira bedeli artış oranı", "iş sözleşmesi feshi savunma", "kira kira tahliye",
                "ihbar süresi iş", "miras payı"]
    K = [{"mevzuat_no": str(100 + i % 2), "madde_no": f"Geçici {i}", "metin": m,
          "mulga": i == 2, "chunk_id": str(i)} for i, m in enumerate(metinler)]
    v = np.random.default_rng(0).normal(size=(5, 16)).astype(np.float32)
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    VektorDeposu(tmp_path).kaydet(K, v)
    b = BM25Okapi([m.split() for m in metinler])
    (tmp_path / "bm25.pkl").write_bytes(pickle.dumps({"bm25": b, "kayit_sayisi": 5}))

    assert not hafif.guncel_mi(tmp_path)
    h = hafif.hazirla(tmp_path)
    assert hafif.guncel_mi(tmp_path)
    for s in ("kira artış", "iş iş feshi", "yok"):
        np.testing.assert_allclose(hafif.HafifBM25(h).get_scores(s.split()),
                                   b.get_scores(s.split()), rtol=1e-5, atol=1e-6)
    np.testing.assert_allclose(hafif.HafifVektor(h) @ v[1], v @ v[1], atol=0.03)
    k = hafif.DiskKayitlar(h)
    assert list(k) == K and k[-1] == K[-1] and k[1:3] == K[1:3]
    assert k.madde_bul("101", "Geçici 3", 5) == [K[3]]


def test_ilgisiz_kurum_yonetmeligi_modele_gosterilmez():
    from core.generate import ilgisiz_kurumu_at

    kanun = {"mevzuat_tur": "Kanun", "mevzuat_adi": "İŞ KANUNU", "madde_no": "17"}
    botas = {"mevzuat_tur": "Cumhurbaskanligi Yonetmeligi", "madde_no": "42",
             "mevzuat_adi": "BOTAŞ KAPSAM DIŞI PERSONEL YÖNETMELİĞİ"}
    liste = [kanun, kanun, botas]
    assert ilgisiz_kurumu_at("ihbar tazminatım kaç hafta", liste) == [kanun, kanun]
    assert ilgisiz_kurumu_at("BOTAŞ personeliyim, ihbar sürem", liste) == liste
    assert ilgisiz_kurumu_at("ihbar sürem", [botas, kanun]) == [botas, kanun]


def test_para_cezasi_tutarinda_guncellik_uyarisi():
    from core.generate import ceza_tutari_var

    assert ceza_tutari_var("Gürültü yapana elli Türk Lirası idarî para cezası verilir.")
    assert ceza_tutari_var("Bin liradan on bin liraya kadar idari para cezası uygulanır.")
    assert not ceza_tutari_var("Faile adlî para cezası verilir. Ücret 100 TL olarak ödenir.")
    assert not ceza_tutari_var("Kira bedeli Türk Lirası olarak belirlenir.")


def test_raf_modunda_siralayici_hicbir_yoldan_yuklenmez():
    """Ayri surecte: ayarlar config okunurken PROVIDER'a gore belirleniyor."""
    import os
    import subprocess
    import sys

    kod = ("import config, server; assert not config.RERANK and not config.VURGU;"
           "server._kaynaklar['retriever'] = type('R', (), {"
           "'reranker': property(lambda s: 1/0)})();"
           "assert server._siralayici() is None;"
           "assert server.vurgu_parcalari('a', 'b', server._kaynaklar) == "
           "[{'metin': 'a', 'vurgu': False}]")
    c = subprocess.run([sys.executable, "-c", kod], cwd=config.ROOT, text=True,
                       capture_output=True, env={**os.environ, "PROVIDER": "raf"})
    assert c.returncode == 0, c.stderr[-600:]
