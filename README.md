# Eventio

Üniversite kulüplerinin etkinlik açtığı, öğrencilerin başvurduğu platform.
Tablolar sunumdaki işlevlerden çıkarıldı: etkinlik oluşturma, başvuru, kontenjan,
katılımcı listesi, duyuru ve bildirim.

Sağlık raporu (Health Medical Code) bu proje değil. Hasta, QR kod ve eczane
tabloları burada yok.

## Kurulum

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

## Tablolar

| Model | Ne işe yarar |
|---|---|
| `User` | Giriş. Rol: öğrenci, kulüp yöneticisi, sistem yöneticisi. `student_number` üniversite kimliği. |
| `Club` | Kulüp profili. Hesabı sistem yöneticisi açar (`created_by`). |
| `ClubMembership` | Kullanıcıyı bir kulübe bağlar. `lead` etkinlik ve duyuru yönetir. |
| `Event` | Başlık, açıklama, yer, başlangıç/bitiş, kontenjan, durum. Geçmiş etkinlikler silinmez; `completed` arşivdir. |
| `Application` | Öğrenci başvurusu. Durum: bekliyor, onay, red veya iptal. Onaylı satırlar katılımcı listesidir. Öğrenci bekleyen/onaylı başvurusunu iptal edip kontenjan varsa yeniden başvurabilir. |
| `Announcement` | Kulüp duyurusu. İsteğe bağlı olarak bir etkinliğe bağlıdır. |
| `Notification` | Başvuru sonucu veya duyuru bildirimi. |

E-posta, üniversite LDAP ve takvim ayrı tablo değil. LDAP `student_number` ile, takvim `Event.start_at` / `end_at` ile temsil edilir.

Filtre için kullanılacak alanlar: kulüp, başlangıç tarihi, etkinlik durumu.

## Kulüp yöneticisi: etkinlik oluşturma / düzenleme / silme

Jira: *Club lead creates event*, *Club lead edits and deletes event*.

### Deneme

```bash
python manage.py migrate
python manage.py seed_lead_demo     # lead / lead12345 kullanıcısı, bir kulüp ve örnek etkinlikler
python manage.py runserver
```

http://127.0.0.1:8000/club/events/ adresine gidip `lead` / `lead12345` ile giriş yapın.

### Sayfalar

| URL | Ne yapar |
|---|---|
| `/club/events/` | Yöneticinin kulüplerine ait etkinlikler, onaylı/bekleyen başvuru sayısı, durum filtresi |
| `/club/events/new/` | Etkinlik oluşturma |
| `/club/events/<id>/edit/` | Etkinlik düzenleme |
| `/club/events/<id>/delete/` | Onay sayfası, ardından silme veya iptal |

### Kurallar

- Yetki `ClubMembership.role == lead` ile verilir. Yönetici sadece kendi kulübünün etkinliklerini görür; başka kulübün etkinliğine giderse 404 alır. Öğrenci veya normal üye 403 alır.
- Bitiş başlangıçtan sonra olmalı. Yeni etkinlik (veya başlangıcı değiştirilen etkinlik) geçmişte başlayamaz. Kontenjan en az 1'dir.
- Durum olarak sadece **taslak** veya **yayında** seçilebilir. Başvuru almış bir etkinlik tekrar taslağa alınamaz.
- Kontenjan, onaylanmış katılımcı sayısının altına düşürülemez.
- Yayındaki bir etkinliğin saati veya yeri değişirse bekleyen/onaylı başvuranlara `Notification` gider.
- **Silme:** Hiç başvuru yoksa etkinlik tamamen silinir. Başvuru varsa silinmez, `cancelled` yapılır ve başvuranlara bildirim gider.
- Bitmiş, `completed` veya `cancelled` etkinlikler arşivdir; düzenlenemez ve silinemez.

### Dosyalar

- `events/permissions.py`: kim hangi kulübü yönetir (`lead_clubs`, `ClubLeadRequiredMixin`)
- `events/forms.py`: `EventForm` ve doğrulama kuralları
- `events/lead_views.py`: liste / oluştur / düzenle / sil (ekip `views.py`'de çakışmadan çalışsın diye ayrı dosya)
- `events/urls.py`, `events/templates/events/...`
- `events/test_club_lead_events.py`: 32 test (`python manage.py test events`)

> Giriş ve kayıt sayfaları `accounts` uygulamasındadır (`/login/`, `/register/`).

## Öğrenci: etkinliğe başvurma

Öğrenciler oturum açtıktan sonra `/events/` adresinden yaklaşan, yayındaki
etkinlikleri görür. **Apply** ile gönderilen başvuru `pending` durumunda
kaydedilir. Aktif veya reddedilmiş bir başvuru varken aynı öğrenci tekrar
başvuramaz. Öğrenci kendi bekleyen/onaylanmış başvurusunu iptal ettikten sonra,
onaylı başvuru sayısı kontenjanın altındaysa yeniden başvurabilir.

## Öğrenci: başvuruyu iptal etme

Öğrenciler `/events/` veya `/my-applications/` sayfalarından bekleyen ya da
onaylanmış kendi başvurularını iptal edebilir. İptal edilen başvuru geçmişte
görünür; onaylı bir başvurunun iptali yeri yeniden açar. Öğrenci, etkinlik
kapasitesi uygunsa etkinlikler sayfasından yeniden başvurabilir.

## Başvuru sonucu e-postası (US9)

Kulüp yöneticisi bir başvuruyu onayladığında veya reddettiğinde öğrenciye
e-posta gönderilir. Admin panelinden başvuru durumu `Approved` / `Rejected`
yapıldığında da aynı e-posta gider.

- E-posta, karar veritabanına kaydedildikten sonra gönderilir
  (`transaction.on_commit`). Kapasite dolu olduğu için reddedilen bir onay
  denemesinde e-posta gitmez.
- Reddedilen başvurularda yöneticinin yazdığı sebep e-postaya eklenir.
- Kayıt sayfasında e-posta zorunludur ve geçerli bir adres olmalıdır (US17).
  Bu kural yeni kayıtlar içindir; eski hesaplara e-posta admin panelinden eklenebilir.
- E-posta adresi olmayan öğrenciye e-posta gönderilmez; karar yine kaydedilir ve
  log'a uyarı düşülür. E-posta gönderilemezse de karar geri alınmaz.
- Demo için **console** e-posta altyapısı kullanılır: yerelde e-postalar
  `runserver` terminaline, Render'da servis log'larına yazılır. Gerçek bir
  e-posta hesabı veya şifre gerekmez; kodda ya da repoda hiçbir e-posta şifresi
  yoktur. Gönderen adresi `DEFAULT_FROM_EMAIL` ortam değişkeniyle değiştirilebilir.

Deneme: `python manage.py seed_lead_demo` ile oluşan öğrencilerin e-posta
adresleri vardır. `lead` ile girip bir etkinliğin **Applications** sayfasından
bekleyen başvuruya karar verin; e-posta terminalde görünür.

Kod: `events/emails.py`, testler: `events/test_application_emails.py`.

## Ücretsiz deneme yayını (Render + Neon)

Bu yapılandırma, Render'ın ücretsiz Python web hizmetini ve Neon'ın ücretsiz
PostgreSQL planını kullanır. Gerçek kullanıcı verisi veya kesintisiz hizmet
gerektiren üretim kullanımı için ücretsiz planların sınırlarını göz önünde
bulundurun.

1. Neon'da ücretsiz bir PostgreSQL projesi oluşturun. Render ile aynı bölgeyi
   seçip **pooled connection string** değerini alın; `sslmode=require` içerdiğini
   kontrol edin.
2. Render'da **New → Blueprint** ile `ikbaliirem/EVENTIO` reposunu bağlayın ve
   `render.yaml` bulunan dalı seçin. PR #2 henüz `main`'e birleştirilmediyse
   `feature/student-event-application` dalını seçin.
3. İstenen `DATABASE_URL` alanına Neon bağlantı adresini girip ücretsiz Blueprint'i
   oluşturun. Render uygulama `SECRET_KEY` ve admin şifresini kendisi üretir.
4. Servis açıldıktan sonra Render'ın **Environment** bölümündeki
   `DJANGO_SUPERUSER_PASSWORD` değerini güvenli biçimde alın. Giriş adı
   `eventio_admin`; yönetim ekranı `/admin/` adresindedir. Parolayı repoya veya
   herkese açık bir mesaja koymayın. Ekip arkadaşlarına ayrı hesaplar açın.

Render ücretsiz web hizmeti 15 dakika istek almazsa uykuya geçer; sonraki ilk
istek yaklaşık bir dakika sürebilir. Render'ın ücretsiz PostgreSQL'i 30 günde
sona erdiği için bu kurulumda Neon kullanılıyor. Neon Free aylık 100 CU-saat ve
proje başına 1 GB saklama alanı sunar; kotalar aşılırsa bağlantılar bir sonraki
dönem başlayana kadar askıya alınabilir. Render free dosya sistemi kalıcı değildir;
buraya yüklenen logo veya diğer medya dosyaları yeniden başlatma/deploy sonrası
kaybolabilir. Ayrıntılar için [Render Free](https://render.com/docs/free) ve
[Neon plan sınırları](https://neon.com/docs/introduction/plans) sayfalarına bakın.

## Arayüz (US13)

Tüm ana sayfalar ortak `events/templates/events/base.html` şablonunu ve
Bootstrap 5.3.9 + Bootstrap Icons 1.13.2'yi kullanır (jsDelivr CDN, SRI
kontrollü). Sayfalar telefonda da okunur; dar ekranda üst menü açılır menüye
dönüşür. Davranışta değişiklik yoktur: URL'ler, form alanları ve kurallar aynıdır.

- Yeni sayfa eklerken `{% extends "events/base.html" %}` kullanın.
- Form alanı için: `{% include "events/includes/field.html" %}` (döngü içinde
  `field` değişkeniyle) ya da tek widget için `{% load ui %}{{ form.alan|bs }}`.
- Uyarı mesajları (`messages`) otomatik olarak Bootstrap alert olarak görünür.
- Yetkisiz sayfalarda ortak tasarımlı bir 403 sayfası (`events/templates/403.html`)
  çıkar; kullanıcıyı rolüne uygun sayfaya geri götüren bir bağlantı içerir.
- Öğrenci etkinlik listesinde kontenjan "X places left" olarak gösterilir.

Testler: `events/test_ui_layout.py`.

## 404 sayfası ve menüde kullanıcı adı (US18)

- Olmayan bir adrese gidildiğinde ortak tasarımlı 404 sayfası (`events/templates/404.html`)
  çıkar. **Back to events** bağlantısı `home` adresine gider; bu adres öğrenciyi etkinlik
  listesine, kulüp yöneticisini kendi etkinliklerine, giriş yapmamış kullanıcıyı giriş
  sayfasına yönlendirir.
- Django bu sayfayı yalnızca `DEBUG` kapalıyken (canlı sitede) kullanır. Yerelde
  `DEBUG=true` ile Django'nun kendi hata sayfası görünür. Yerelde denemek için:
  `DEBUG=false SECRET_KEY=yerel-deneme ALLOWED_HOSTS=127.0.0.1 python manage.py runserver --insecure`
  (canlı ayarlar HTTPS beklediği için bu modda giriş yapılamayabilir; 404 sayfası yine görünür).
- Menüde **Log out** düğmesinin yanında giriş yapan kullanıcının kullanıcı adı görünür
  (geniş ekranlarda ad soyad da gösterilir).

Testler: `events/test_us18_404_username.py`.

