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
