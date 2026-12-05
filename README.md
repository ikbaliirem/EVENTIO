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
| `Application` | Öğrenci başvurusu. Durum: bekliyor, onay, red. Onaylı satırlar katılımcı listesidir. Aynı öğrenci aynı etkinliğe bir kez başvurur. |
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

> `accounts/` altındaki giriş sayfası (`registration/login.html`) sadece test içindir. Giriş görevi birleşince onunla değiştirilmeli.

## Öğrenci: etkinliğe başvurma

Öğrenciler oturum açtıktan sonra `/events/` adresinden yaklaşan, yayındaki
etkinlikleri görür. **Apply** ile gönderilen başvuru `pending` durumunda
kaydedilir. Aynı öğrenci aynı etkinliğe tekrar başvuramaz; onaylı başvuru sayısı
kontenjana ulaştıysa yeni başvuru alınmaz.
