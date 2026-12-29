"""Proje geneli ayarlar. .env varsa oradan okur, yoksa makul varsayilanlar."""
from pathlib import Path
import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROOT = Path(__file__).parent
RAW_DIR = ROOT / "data" / "raw"
INDEX_DIR = ROOT / "data" / "index"
CERT_BUNDLE = ROOT / "certs" / "mevzuat-ca-bundle.pem"

for d in (RAW_DIR, INDEX_DIR):
    d.mkdir(parents=True, exist_ok=True)

# --- scraper ---
BASE_URL = "https://www.mevzuat.gov.tr"
SCRAPE_DELAY = float(os.getenv("SCRAPE_DELAY", "1.5"))
SCRAPE_CONTACT = os.getenv("SCRAPE_CONTACT", "")
USER_AGENT = (
    f"mevzuat-rag/0.1 (kisisel arastirma projesi"
    + (f"; iletisim: {SCRAPE_CONTACT}" if SCRAPE_CONTACT else "")
    + ")"
)

# --- embedding ---
EMBED_MODEL = os.getenv("EMBED_MODEL", "Qwen/Qwen3-Embedding-0.6B")
EMBED_DEVICE = os.getenv("EMBED_DEVICE", "cuda")
if os.getenv("PROVIDER", "local").lower() == "raf":
    # Ekran karti 26B modele ait (3,1 GB / 4 GB). Gomucu ve yeniden
    # siralayici da karta yuklenince ikisi birden sigmiyor ve arama
    # dakikalarca takiliyor. .env'deki EMBED_DEVICE=cuda diger saglayicilar
    # icin yazildigindan burada ayri bir ayar kullaniliyor.
    EMBED_DEVICE = os.getenv("RAF_EMBED_DEVICE", "cpu")

# Arama indeksini az RAM ile ac (core/hafif.py). Olculdu, 275 bin madde:
#     vektor + kayit + BM25    4,0 GB  ->  0,31 GB
#     BM25 sorgusu             1,56 sn ->  0,001 sn   (puanlar ayni)
#     vektor ilk 20            20 / 20 ->  19,84 / 20 ortak
HAFIF_ARAMA = os.getenv("HAFIF_ARAMA", "1" if os.getenv(
    "PROVIDER", "local").lower() == "raf" else "0") not in ("0", "false", "hayir")

# Gomucu islemcideyken 16 bit yuklensin mi. Olculdu (12 sorgu, ayri surecler):
#     32 bit   3,67 GB   0,52 sn/sorgu
#     16 bit   2,26 GB   1,24 sn/sorgu   vektorler ayni (benzerlik 0,9997+)
#      8 bit   3,71 GB   0,17 sn/sorgu   BOZUK (benzerlik 0,44) -- kullanma
# Raf 3 GB RAM kullanirken bilgisayarda 0,4 GB bos kaliyordu.
EMBED_CPU_16BIT = os.getenv("EMBED_CPU_16BIT", "1" if os.getenv(
    "PROVIDER", "local").lower() == "raf" else "0") not in ("0", "false", "hayir")
EMBED_BATCH = int(os.getenv("EMBED_BATCH", "8"))
EMBED_MAX_SEQ = int(os.getenv("EMBED_MAX_SEQ", "512"))

# --- yeniden siralama (cross-encoder) ---
RERANK = os.getenv("RERANK", "1") not in ("0", "false", "hayir")
if os.getenv("PROVIDER", "local").lower() == "raf":
    # Siralayici islemcide 2 GB'tan fazla RAM ister ve Raf'la sigmaz. Onsuz
    # olculdu (34 soru, Raf'in tahminleriyle):
    #     siralayici acik     R@10 0,97   MRR 0,870
    #     siralayici kapali   R@10 1,00   MRR 0,747
    # Cevabi yazan model ilk maddelerin hepsini okudugu icin onemli olan
    # sira degil, dogru maddenin listede olmasi. RAF_RERANK=1 ile acilir.
    RERANK = os.getenv("RAF_RERANK", "0") not in ("0", "false", "hayir")
# Siralayici modeli hic yuklenebilsin mi. Arama disinda uc yer daha onu
# yukluyordu: madde ici vurgu, karar aramasi, arsiv. Raf modunda sitede
# olculdu: vurgu yuzunden islemcide yuklenip tek soruyu dakikalarca bekletti.
SIRALAYICI_VAR = RERANK or os.getenv("PROVIDER", "local").lower() != "raf"
RERANK_MODEL = os.getenv("RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
RERANK_BATCH = int(os.getenv("RERANK_BATCH", "6"))
# Cross-encoder maddenin ilk max_seq token'ini goruyor. 256 token
# (~768 karakter) kulliyattaki 58.975 maddeyi (%34) kesiyordu.
# Olculdu (150 soruluk sette, tek yonlu artis):
#     256 -> MRR 0.447, ilk-5 85
#     384 -> MRR 0.457, ilk-5 85
#     512 -> MRR 0.474, ilk-5 89
# Bedeli sorgu basina 1.21 sn yerine 1.45 sn. Yigin 12'den 6'ya
# dusuruldu: 4 GB VRAM'de uzun dizi ile 12'lik yigin sigmiyor.
RERANK_MAX_SEQ = int(os.getenv("RERANK_MAX_SEQ", "512"))
# Ilk asamadan kac aday alinip yeniden siralanacak.
# Olculen en iyi nokta 25. Genisletmek tavani yukseltiyor (12 adayda ilk
# asama dogru maddeyi %88, 50 adayda %97 oranda havuza sokuyor) ama cikti
# degismiyor: darbogaz aday havuzu degil, siralayicinin karari. 50 ile 25
# ayni sonucu veriyor, 25 daha hizli.
RERANK_ADAY = int(os.getenv("RERANK_ADAY", "25"))
# Cross-encoder girdilerinde Turkce harfleri ASCII'ye katla
RERANK_KATLA = os.getenv("RERANK_KATLA", "1") not in ("0", "false", "hayir")
# Nihai siralamada cross-encoder puaninin agirligi (kalani ilk asamanin RRF'i).
# 1.0 = yalnizca cross-encoder, 0.0 = yalnizca ilk asama.
RERANK_AGIRLIK = float(os.getenv("RERANK_AGIRLIK", "0.9"))
# Ek/Gecici maddelere verilen kucuk siralama cezasi (0 = kapali)
EK_MADDE_CEZASI = float(os.getenv("EK_MADDE_CEZASI", "0.05"))
# Normlar hiyerarsisine gore siralama (kanun > yonetmelik > teblig)
HIYERARSI = os.getenv("HIYERARSI", "1") not in ("0", "false", "hayir")

# --- yazim duzeltme ---
# Aksansiz yazilan sorguyu kulliyattan cikarilan sozlukle gercek yazimina cevirir
YAZIM_DUZELT = os.getenv("YAZIM_DUZELT", "1") not in ("0", "false", "hayir")

# --- sorgu genisletme ---
# Sorguyu aramadan once LLM'e verip hukuk terimleriyle zenginlestirir.
# Her aramaya bir LLM cagrisi ekler; varsayilan kapali.
SORGU_GENISLET = os.getenv("SORGU_GENISLET", "0") not in ("0", "false", "hayir")
# Genisletmeyi hangi model yapsin. Cevap ureticisinden ayri tutuluyor: bu is
# basit (8 terim uretmek) ve gecikmeye cok duyarli, cevap uretimi ise degil.
GENISLET_PROVIDER = os.getenv("GENISLET_PROVIDER", os.getenv("PROVIDER", "local")).lower()
# Uyarlamali genisletme esigi: en iyi adayin cross-encoder puani bunun
# altindaysa sorgu genisletilip tekrar aranir. Yuksek esik = daha cok
# genisletme = daha yavas ama daha isabetli.
GENISLET_ESIK = float(os.getenv("GENISLET_ESIK", "0.5"))

# --- generation ---
PROVIDER = os.getenv("PROVIDER", "local").lower()

# PROVIDER=raf: ayni bilgisayarda calisan Raf programi (Gemma 4 26B,
# https://github.com/berkaytaygurt/raf-llm). Hicbir sey disari gitmez;
# adres bu bilgisayar disinda bir yer olursa Generator calismayi reddeder.
RAF_URL = os.getenv("RAF_URL", "http://127.0.0.1:8801")
# Raf'in baglami 4096 token ve saniyede ~35 token okuyor. 6000 karakter
# yaklasik 2300 token, yani cevaptan once ~65 saniye okuma demek.
RAF_BAGLAM_KARAKTER = int(os.getenv("RAF_BAGLAM_KARAKTER", "6000"))
RAF_ZAMAN_ASIMI = float(os.getenv("RAF_ZAMAN_ASIMI", "300"))
if PROVIDER == "raf":
    # Gomucu ve siralayici her acilista huggingface.co'ya guncelleme
    # soruyordu (soru metni gitmiyor ama "tamamen yerel" sozunu bozuyor).
    # Modeller indirilmis olmali; ilk kurulumda HF_HUB_OFFLINE=0 verin.
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
# Olculdu: buyuk model ayni istegi 36.7 saniyede donduruyor ve sik sik 503
# veriyor; flash-lite 0.9 saniyede ve dogru cevapliyor. Bu isin (verilen
# maddeyi okuyup ozetlemek) buyuk modele ihtiyaci yok.
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest")
# Birincil model mesgulse (503) sirayla denenir
# Cevap uretimi icin toplam sure butcesi (saniye). Asilirsa hizli hata
# verilir; tunel zaten 100 saniyede kopuyor.
GEMINI_SURE_BUTCESI = float(os.getenv("GEMINI_SURE_BUTCESI", "45"))
GEMINI_YEDEK_MODELLER = [
    m.strip() for m in os.getenv(
        "GEMINI_YEDEK_MODELLER", "gemini-3.5-flash,gemini-3.7-flash,gemini-flash-latest"
    ).split(",") if m.strip()
]
LOCAL_MODEL_PATH = os.getenv("LOCAL_MODEL_PATH", "models/qwen2.5-3b-instruct-q4_k_m.gguf")
# 3B model tamamen GPU'ya alindiginda (=-1) 4 GB kartta arama modelleriyle
# cakisiyor. Windows hata vermiyor, sessizce sistem bellegine tasiyor ve
# arama 1.5 saniye yerine 67 saniye suruyordu. Olculdu: temiz kartta 3.46 GB
# bos var; embedding 1.2 + siralayici 1.1 + 3B model 2.0 = 4.3 GB.
# Cevap uretimi islemcide yavas ama arama hizli kaliyor -- dogru takas bu,
# cunku her sorgu arama yapiyor, cevap ise istege bagli.
LOCAL_GPU_LAYERS = int(os.getenv("LOCAL_GPU_LAYERS", "0"))
LOCAL_CTX = int(os.getenv("LOCAL_CTX", "8192"))

# Sunucu acilirken modelleri onceden yukle. Olculdu: ilk soru 168.2 sn,
# sonrakiler 20.5 sn -- aradaki ~148 saniye tembel yuklemenin bedeli ve
# faturayi ilk kullanici oduyor. Isitma bunu acilisa tasiyor.
ISITMA = os.getenv("ISITMA", "1") not in ("0", "false", "hayir")

# Belgedeki kisi adlarini yerel modele buldur. Olculdu (7 belge turu,
# 19 gold isim): sabit 71 kisilik sozluk 3/19 buluyor, yerel model
# 19/19 ve sifir gurultu. Bedeli ~10 sn/belge -- yukleme 0,1 sn'den
# buna cikiyor. Kapatilirsa isim tespiti yine sabit sozluge duser.
AD_BUL = os.getenv("AD_BUL", "1") not in ("0", "false", "hayir")

# mevzuat.gov.tr tur kodlari (MevzuatTur parametresi)
MEVZUAT_TURLERI = {
    1: "Kanun",
    2: "Cumhurbaskanligi Kararnamesi",
    3: "Kanun Hukmunde Kararname",
    4: "Tuzuk",
    7: "Cumhurbaskanligi Yonetmeligi",
    8: "Kurum ve Kurulus Yonetmeligi",
    9: "Teblig",
    21: "Yonetmelik",
}


# --- sunucu ---
# Varsayilan olarak yalnizca kendi makinende dinler. Baskasinin erisebilmesi
# icin HOST=0.0.0.0 yapilir; o durumda sifre zorunludur (bkz. server.py).
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))
KULLANICI = os.getenv("AIBARS_KULLANICI", "")
SIFRE = os.getenv("AIBARS_SIFRE", "")

# Mahkeme kararlari cevaba ayri bir bolum olarak eklensin mi. Kapatildiginda
# kararlar yalnizca arayuzde listelenir, uretilen cevaba girmez -- yerel
# modelin baglam penceresi dar oldugu icin bu bazen mevzuat cevabini
# zayiflatiyor.
KARARLARI_CEVABA_KAT = os.getenv("KARARLARI_CEVABA_KAT", "1") == "1"

# Sorgunun soru kaliplarindan arindirilmis halini de ayri bir sinyal olarak
# aramak. Olculen sorun: "kidem tazminati sartlari" dogru maddeyi 1. sirada
# getiriyor, ayni seyi soran dogal cumle 21. siraya dusuruyor.
CEKIRDEK_SORGU = os.getenv("CEKIRDEK_SORGU", "1") not in ("0", "false", "hayir")
CEKIRDEK_AGIRLIK = float(os.getenv("CEKIRDEK_AGIRLIK", "1.0"))

# Gemini icin gunluk sert istek tavani. Google'in butce uyarisi harcamayi
# durdurmaz, yalnizca haber verir; bu sayac durdurur. Sayac diske yaziliyor,
# surec yeniden baslasa da gunluk toplam korunuyor.
GEMINI_GUNLUK_SINIR = int(os.getenv("GEMINI_GUNLUK_SINIR", "1500"))

# Gunluk SERT MALIYET tavani (ABD dolari). Istek sayisi tek basina
# koruma saglamiyor: bir cagrinin maliyeti 100 kat degisiyor.
#     terim cikarma       ~200 token
#     cevap uretme        ~20.000 token (10 madde metni istemde)
# Yani 1500 isteklik tavan, isin cinsine gore 5 TL de olabilir 300 TL de.
# OLCULDU: 1-2 Eylul'de 102 test sorusu tam boru hattindan gecirildi ve
# tek gunde faturanin buyuk kismi orada olustu; sayac 1500'e hic
# yaklasmamisti, yani tavan hic devreye girmedi. Normal site kullanimi
# gunde ~2 TL (92 istek), bu yuzden 1 dolarlik tavan gundelik kullanimi
# hic etkilemiyor ama kacan bir toplu isi durduruyor.
GEMINI_GUNLUK_USD = float(os.getenv("GEMINI_GUNLUK_USD", "1.00"))

# Genisletme uyarlamali calisir: yalnizca ilk arama zayif sonuc verdiginde
# tetiklenir. Olculdu -- 448 sorgunun yalnizca 28'inde (%6) devreye girdi,
# yani fikir test bile edilmemis oldu. Bu bayrak esigi atlayip her sorguda
# genisletir; fikrin gercek etkisini olcmek icin.
GENISLET_HEP = os.getenv("GENISLET_HEP", "0") not in ("0", "false", "hayir")

# Sorgu genisletme gibi KUCUK isler icin ayri, hizli model. Olculdu --
# ayni onemsiz istek ("tek kelime yaz") su surelerde donuyor:
#     gemini-3.6-flash          36.7 sn  (ve sik sik 503)
#     gemini-flash-lite-latest   0.6 sn
# Genisletme kisa bir terim listesi uretiyor; buyuk model gereksiz.
GEMINI_HIZLI_MODEL = os.getenv("GEMINI_HIZLI_MODEL", "gemini-flash-lite-latest")

# Sorunun kulliyatla ilgili olup olmadigini ayiran esik (KULLANICININ ham
# sorusunun vektor benzerligi; genisletilmis sorgudan olculemez cunku
# genisletme hukuk terimleri ekleyip alakasiz sorularin puanini da
# yukseltiyor -- "kahve nasil demlenir" 0.631'den 0.728'e cikiyor).
#
# Olculdu (69 gercek hukuk sorusu + 10 alakasiz soru):
#
#     gercek sorular    en dusuk 0.548   ortanca 0.701
#     alakasiz sorular  en yuksek 0.631  ortanca 0.508
#
# Araliklar CAKISIYOR. Esik tablosu:
#
#     esik   yanlis engellenen   yakalanan sacma
#     0.50           0                5/10
#     0.55           1                6/10
#     0.60           6                9/10
#
# 0.50 secildi: gercek bir soruyu engellemek, sacma bir soruyu kacirmaktan
# cok daha kotu -- kacan sacma soruyu zaten modelin "bulamadim" kurali
# yakaliyor. Ilk denemede 0.60 konulmustu ve 69 sorunun 6'sini engelliyordu.
GUVEN_ESIGI = float(os.getenv("GUVEN_ESIGI", "0.50"))

# Madde metninde soruyla ilgili cumleyi isaretleme. VARSAYILAN KAPALI:
# olculdu, cross-encoder ile madde basina 3 saniye suruyor (6 madde = 18
# saniye) ve bu, zaten 6-12 saniye olan sorguyu kullanilamaz hale getiriyor.
#
# Isabet olculdu (10 soru): gomme benzerligiyle %60, cross-encoder ile %86.
# Yani ozellik CALISIYOR, yalnizca pahali. Kullanici istedigi sorguda
# acabilsin diye istek basina da verilebiliyor (Soru.vurgu).
# Varsayilan ACIK: kullanici istedi. Bedeli yukarida yazili --
# madde basina ~1-3 saniye, 10 maddede sorguya 10-30 saniye ekliyor.
VURGU = SIRALAYICI_VAR and os.getenv(
    "VURGU", "1") not in ("0", "false", "hayir")

# Sorgu genisletme yalnizca ZAYIF sorgularda calissin. Ham sorgunun vektor
# benzerligi bu degerin USTUNDEYSE genisletme atlanir.
#
# Olculdu: genisletme sorgu basina +4.09 saniye ekliyor (ham arama 0.66,
# yeniden siralama 0.83). Bu, toplam surenin yarisindan fazlasi. Oysa
# genisletmenin faydasi zayif sorgularda -- guclu bir sorgu zaten dogru
# maddeyi buluyor.
#
# Gercek soru puanlarinin ortancasi 0.701; 0.72 esigi sorgularin yaklasik
# yarisini genisletmeden gecirir.
GENISLET_YETER = float(os.getenv("GENISLET_YETER", "0.72"))

# Cok olgulu sorulari hukuki meselelere ayirip her birini ayri arama.
# Olculen sorun: avukat somut dosyayla gelir ("isci 4 yil 11 ay calisti,
# devamsizlik nedeniyle savunma almadan feshetti, fesih gecerli mi") ve tek
# vektor bu uc meselenin bulanik ortalamasi oluyor; sistem hicbirinin
# maddesini bulamayip "dayanak bulamadim" diyordu.
MESELE_AYIR = os.getenv("MESELE_AYIR", "1") not in ("0", "false", "hayir")

# Cok olgulu soruda her meseleyi HyDE tahminiyle birlikte aramak ve
# sonuclari sirayla (her meseleden birer madde) dizmek.
#
# OLCULDU (14 olay, 39 dogru madde, yeniden siralama kapali, Raf 26B):
#
#                                     R@10   R@20   P@10   nDCG@10
#     olay oldugu gibi                0,31   0,38   0,09     0,24
#     yalniz meseleler (RRF)          0,41   0,56   0,11     0,33
#     mesele + tahmin, sirayla        0,67   0,72   0,19     0,55
#
# HyDE acikken mesele ayirma HIC devreye girmiyordu: HyDE dali once
# calisip donuyordu. Bu bayrak acikken once meselelere bakiliyor.
# Bedeli olay basina ~45 saniye model suresi; yalnizca Raf'ta acik,
# diger saglayicilarda davranis degismedi.
MESELE_HYDE = os.getenv("MESELE_HYDE", "1" if PROVIDER == "raf" else "0"
                        ) not in ("0", "false", "hayir")

# Tek bir kuruma ozel yonetmelikler (sirket, universite, bakanlik
# personeli) soru o kurumu anmiyorsa genel kanunlarin gerisine alinsin.
#
# NEDEN: "ihbar tazminatim kac hafta" sorusunda BOTAS Kapsam Disi Personel
# Yonetmeligi m.42 ("16 hafta") cevaba girdi. Madde gercek, sayi kaynakta
# var; atif ve sayi denetimi bunu yakalayamaz, ama siradan isci icin yanlis.
#
# OLCULDU (Raf tahminleri, siralayici kapali), RRF puani su sayiyla carpiliyor:
#     genel / kurum   34 soru MRR   R@10    14 olay R@10
#       1    / 1         0,747      1,00        0,67
#       0,9  / 0,7       0,796      1,00        0,69     <- secilen
#       0,6  / 0,3       0,796      1,00        0,69
# Daha sert geri itmek kazandirmiyor, yonetmelik sorularini dusuruyor.
KURUM_GERI = os.getenv("KURUM_GERI", "1" if PROVIDER == "raf" else "0"
                       ) not in ("0", "false", "hayir")
KURUM_AGIRLIK = float(os.getenv("KURUM_AGIRLIK", "0.7"))
GENEL_AGIRLIK = float(os.getenv("GENEL_AGIRLIK", "0.9"))


# --- olcum gunlugu ---
# Hangi sorgunun yavas ya da zayif oldugunu ancak gercek kullanimda
# gorebiliyoruz; sure ve guven puani kayitli olmazsa elimizde "avukat
# sikayet etti" disinda isaret kalmiyor.
#
# VARSAYILAN KAPALI. Kayit SORU METNINI de tutuyor ve site disariya
# aciksa baskalarinin sorgulari da yazilir; bu, sahibinin bilerek
# vermesi gereken bir karar.
METRIK = os.getenv("METRIK", "0") not in ("0", "false", "hayir")
METRIK_YOLU = ROOT / "data" / "metrik.jsonl"


# --- uzun maddelerin kuyrugu (parent-child) ---
# Gomme penceresi 512 token; olculdu, maddelerin %17,9'u bunu asiyor ve
# tum icerigin %22,8'i vektore hic girmiyor. Izole olcum (40 uzun kanun
# maddesi, saf vektor aramasi): maddenin BASINDAN alinan ifade 36/40
# bulunuyor, SONUNDAN alinan 13/40.
#
# OLCULDU VE KAPATILDI. Fikir dogruydu ama sorun ZATEN COZULMUSTU:
# BM25 maddenin tamamini goruyor, pencere siniri yok. Yukaridaki 0,151
# rakami SAF VEKTOR aramasindan; gercek hibrit hatta kuyruk zaten
# bulunuyordu. Tam arama hattinda olculdu (40 uzun madde + 34 soruluk set):
#
#     kuyruk testi   cocuk kapali MRR 0,249  ->  acik 0,244
#     olcum seti     cocuk kapali MRR 0,734  ->  acik 0,688  (1. sirada 23 -> 20)
#
# Yani kuyrugu duzeltmiyor, genel isabeti DUSURUYOR: cocuklar RRF'e uzun
# maddeler icin fazladan aday sokuyor ve siralamayi seyreltiyor. Kod ve
# testler duruyor (hat degisirse yeniden olculebilir), indeks dosyalari
# silindi.
COCUK_ARAMA = os.getenv("COCUK_ARAMA", "0") not in ("0", "false", "hayir")


# --- HyDE ---
# Soruyu once kanun diline cevirip oyle aramak. Olculdu (34 soru):
#     ham sorgu                     1. sirada 23/34   MRR 0,734   1,6 sn
#     KISA HyDE (1 cumle, 154 kar.) 1. sirada 32/34   MRR 0,956   4,7 sn
# Uzun HyDE hem yavas hem daha kotu: 550 karakterlik metin ~80 arama
# terimi demek ve BM25 275 bin belgeyi o kadar terimle tariyor.
#
# Madde atifli sorgularda ("TBK 344") devreye girmez.
# VARSAYILAN SAGLAYICIYA BAGLI. HyDE'nin kendisi iyi bir fikir ama iyi bir
# model istiyor: soruyu KANUN DILINDE bir hukum gibi yeniden yazmasi lazim.
#
# Gemini ile olculdu   : MRR 0,734 -> 0,956, ilk sirada 23/34 -> 32/34
# Qwen3-4B ile olculdu : HyDE acik 0,682 / kapali 0,756  (34 soru, rerank acik)
#                        ilk-1  22/34 vs 24/34
#                        ilk-3  22/34 vs 26/34
#                        ilk-5  27/34 vs 29/34
#                        sure   12,55 vs 8,79 sn/soru
#
# Yerel model dort olcutte de kotulestiriyor ve %30 yavaslatiyor. Sebebi
# ciktisinda gorunuyor: hukum yazmak yerine soruyu tekrar ediyor ya da
# hukuken yanlis bir sey uyduruyor ("Ayipli arac sahibi araci hemen teslim
# etmek zorundadir"). Ozellik duruyor; HYDE=1 ile elle acilabilir.
_HYDE_VARSAYILAN = "0" if PROVIDER == "local" else "1"
HYDE = os.getenv("HYDE", _HYDE_VARSAYILAN) not in ("0", "false", "hayir")

# HyDE aciktayken HAM SORUYU da ayri bir sinyal olarak RRF'e katma
# agirligi. 0 = katma (yalnizca HyDE metniyle ara).
#
# NEDEN: HyDE uretilen metin hukmun mekanizmasini yaziyor ama sorunun
# KONUSUNU dusurebiliyor. "uyusturucu madde ticareti sucunda etkin
# pismanlik" sorusunda uretilen metinde "uyusturucu" gecmiyor; TCK'da
# "Etkin pismanlik" baslikli 11 madde var ve dogru olan (m.192) ilk
# 8'e bile girmiyordu.
#
# Iki BASARISIZ deneme once yapildi (core/hyde.py'de yazili): metinleri
# birlestirmek ve isteme "konuyu koru" kurali eklemek. Bu ucuncu yol
# farkli: metinler degil SIRALAMALAR birlestiriliyor, yani HyDE'nin
# sorgusu bozulmuyor.
#
# OLCULDU (34 soruluk set, ayni HyDE metinleriyle uc agirlik):
#
#     agirlik   MRR     1. sirada   ilk 20'de   TCK m.192
#        0,0    0,951     32/34       33/34     bulunamadi
#        0,5    0,927     30/34       34/34     2. sirada
#        1,0    0,931     30/34       34/34     1. sirada
#
# BU BIR TAKAS, KAYIP DEGIL -- ve dogru olcu MRR degil.
# Cevabi ureten model ilk 10 maddeyi goruyor; dogru maddenin 1. mi 2. mi
# oldugu cevabi neredeyse hic degistirmiyor, LISTEDE OLUP OLMADIGI her
# seyi degistiriyor. Fuzyon iki soruyu birinci siradan dusuruyor ama
# hicbir soruyu kaybetmiyor (33/34 -> 34/34) ve HyDE'nin konuyu
# dusurdugu sinifi kurtariyor: m.192 sorusunda sistem "dayanak
# bulamadim" diyordu, simdi dogru maddeyi birinci sirada veriyor.
HYDE_HAM_AGIRLIK = float(os.getenv("HYDE_HAM_AGIRLIK", "1.0"))

# Yerel kulliyatta karar bulunamadiginda Yargitay'dan CANLI cekilsin mi.
# Onceden indirilen kararlar elle secilmis 55 anahtar kelimeyle
# sinirliydi; listede olmayan konuda karar bolumu bos geliyordu. Canli
# cekim olculdu: arama 0,6 sn + 5 belge 3,9 sn = 4,5 sn, 429 cikmadi.
# Cevaba ~5 saniye ekliyor, bu yuzden YALNIZCA yerel sonuc zayifken
# devreye giriyor. Kapatmak icin CANLI_KARAR=0.
#
# PROVIDER=raf "hicbir sey disari cikmasin" demek; canli cekim ise sorudan
# cikan terimleri Yargitay sitesine gonderiyor. O yuzden orada kapali gelir,
# isteyen CANLI_KARAR=1 ile acar.
CANLI_KARAR = os.getenv("CANLI_KARAR", "0" if PROVIDER == "raf" else "1"
                        ) not in ("0", "false", "hayir")

# Kararlarda CANLI katman ana katman mi, yedek mi.
#
# "1" (varsayilan, kullanicinin karari): her soruda once Yargitay'a
# canli cikilir; yerel kulliyat yalnizca canli basarisiz oldugunda ya da
# daha kotu sonuc verdiginde devreye girer. Gerekce: onceden indirilen
# kulliyat elle yazilmis anahtar listesiyle sinirliydi ve nadir konuyu
# hicbir zaman kapsayamaz -- Yargitay'da milyonlarca karar var.
#
# "0": yerel once, canli yedek (eski davranis). Daha hizli ve
# Yargitay'in erisilebilirligine bagimli degil, ama kapsama elle
# secilmis konularla sinirli.
#
# BEDELI OLCULDU: canli katman soru basina +5-11 saniye ekliyor ve
# Yargitay 429 (Too Many Requests) donebiliyor -- bugun tek istemcili
# bir cekimde 1.253 belge (%17) bu yuzden dusmustu. Yerel katmanin
# YEDEK olarak durmasi bu yuzden onemli: Yargitay cekilirse sistem
# kararsiz kalmiyor, elindekiyle cevap veriyor.
CANLI_ONCE = os.getenv("CANLI_ONCE", "1") not in ("0", "false", "hayir")
