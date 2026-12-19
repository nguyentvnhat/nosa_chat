# Cập nhật bản mới lên VPS

Checklist để tự đưa một bản Uway Chat mới lên VPS đang chạy, và cài VPS mới
(xem cuối trang). Hiện chỉ áp dụng
cho phần chat (Zulip). Phần `nosa_agent` (bot Trợ lý, từ E1) sẽ được bổ sung khi
cài lên VPS lần đầu.

`tools/nosa/release.sh` làm đúng các bước dưới đây theo cùng thứ tự. Dùng script
hoặc làm tay đều được.

## Môi trường hiện tại

| Mục | Giá trị |
|---|---|
| Địa chỉ | https://chat.uway.asia |
| VPS | `184.168.122.14`, Ubuntu 24.04, user `kelpyadmin` (docker cần `sudo`) |
| Thư mục cài đặt | `/opt/zulip/docker-zulip` (docker-zulip, nhánh `main`) |
| Image | `ghcr.io/nguyentvnhat/nosa-chat:<mã commit>` (public) |
| Cổng | Zulip chỉ nghe `127.0.0.1:8080`; Apache (vhost `chat.uway.asia.conf` + certbot) chuyển tiếp từ 443 |
| Cấu hình | `compose.override.yaml` (dòng `image:`), bí mật trong `.env` (không chia sẻ, không commit) |
| Sao lưu | `/opt/zulip/backups/` (lúc release); hằng đêm trong `daily/` và `weekly/` |

VPS dùng chung với các website khác (Apache, MySQL, Node). Không sửa vhost khác
của Apache.

## Trên Mac

1. Code đã merge vào `main`, đã push, test đã pass. Lấy mã commit:

   ```bash
   git fetch origin && git rev-parse --short origin/main
   ```

   Các lệnh dưới dùng `abc1234` làm ví dụ; thay bằng mã thật.

2. Build image. Bước này mất khoảng 45 phút. Cần `--no-cache`, nếu không Docker
   dùng lại bản clone cũ và thiếu commit mới.

   ```bash
   [ -d ~/.cache/nosa-docker ] || git clone https://github.com/zulip/docker-zulip.git ~/.cache/nosa-docker
   cd ~/.cache/nosa-docker && git pull --ff-only && docker build --no-cache \
       --build-arg ZULIP_GIT_URL=https://github.com/nguyentvnhat/nosa_chat.git \
       --build-arg ZULIP_GIT_REF=abc1234 \
       -t ghcr.io/nguyentvnhat/nosa-chat:abc1234 .
   ```

3. Push image lên GitHub. Nếu bị từ chối, chạy lại `docker login ghcr.io` bằng
   token có quyền `write:packages`.

   ```bash
   docker push ghcr.io/nguyentvnhat/nosa-chat:abc1234
   ```

## Trên VPS

Các lệnh chạy trong `/opt/zulip/docker-zulip`.

4. **Xác nhận đúng máy.** Kết quả phải là `184.168.122.14`.

   ```bash
   curl -4 -s ifconfig.me; echo
   ```

5. **Đổi image và tải về trước.** Web vẫn chạy bình thường trong bước này. Ghi
   lại tag cũ để quay lại khi cần.

   ```bash
   grep 'image:' compose.override.yaml
   sudo nano compose.override.yaml   # đổi tag trên dòng image: thành abc1234
   sudo docker compose config --quiet && sudo docker compose pull zulip
   ```

6. **Sao lưu. Không được bỏ qua.** Đây là cách duy nhất cứu dữ liệu nếu migration
   hỏng.

   ```bash
   sudo docker compose exec zulip /sbin/entrypoint.sh app:backup && \
   sudo mkdir -p /opt/zulip/backups && \
   sudo docker compose run --rm --no-deps -v /opt/zulip/backups:/backup zulip \
       tar czf /backup/$(date +%F-%H%M)-truoc-abc1234.tar.gz -C /data . && \
   ls -lh /opt/zulip/backups/
   ```

7. **Khởi động bản mới.** Migration tự chạy khi container khởi động. Web gián
   đoạn khoảng 1–2 phút.

   ```bash
   sudo docker compose up -d --wait zulip
   ```

8. **Kiểm tra.** Mở https://chat.uway.asia, đăng nhập, gửi thử một tin nhắn,
   kiểm tra tính năng vừa thêm.

## Khi có lỗi

1. Xem log trước, đừng vội quay lại bản cũ. Phần lớn lỗi sửa được mà không cần
   khôi phục DB.

   ```bash
   sudo docker compose logs --tail 60 zulip
   ```

2. Nếu phải quay lại: migration chỉ chạy một chiều, nên image cũ không chạy được
   trên DB đã migrate. Phải đổi `image:` về tag cũ **và** khôi phục bản sao lưu ở
   bước 6. Tin nhắn gửi sau lúc sao lưu sẽ mất.

   ```bash
   sudo nano compose.override.yaml   # đổi image: về tag cũ
   sudo docker compose stop zulip
   sudo docker compose run --rm --no-deps -v /opt/zulip/backups:/backup zulip \
       tar xzf /backup/<file-sao-lưu>.tar.gz -C /data
   sudo docker compose run --rm --no-deps --entrypoint sh zulip -c 'ls -1t /data/backups/'
   sudo docker compose run --rm zulip app:restore <file backup-*.sql mới nhất>
   sudo docker compose up -d --wait zulip
   ```

   Quy trình khôi phục này chưa được chạy thử trên VPS; nên tập một lần khi chưa
   có dữ liệu quan trọng.

## Ghi nhớ

- Luôn dùng tag là mã commit, không dùng `latest`, để biết VPS đang chạy code
  nào và quay lại được.
- Dọn bớt bản sao lưu cũ trong `/opt/zulip/backups/` để không đầy ổ đĩa
  (`release.sh` giữ 5 bản; `backup.sh` tự dọn `daily/` và `weekly/`).
- Cài đặt tổ chức sau khi tạo: `docs/nosa/org-setup.md`.

## Nhiều VPS

Mọi VPS chạy cùng image; chỉ khác domain, mật khẩu và dữ liệu. Danh sách VPS
nằm trong `tools/nosa/vps.tsv`, nhật ký phiên bản trong `docs/nosa/vps-log.md`.

```bash
tools/nosa/vps.sh all status       # bản đang chạy trên từng VPS
tools/nosa/vps.sh trivo release    # cập nhật một VPS (rồi commit vps-log.md)
tools/nosa/vps.sh trivo rollback
tools/nosa/vps.sh trivo restart
tools/nosa/vps.sh trivo logs
```

## Cài VPS mới

Cần VPS Ubuntu 22.04/24.04 trống, từ 4 GB RAM, và bản ghi DNS `A` của domain
trỏ về IP của VPS.

1. Cài chat. Cuối cùng script in link tạo tổ chức; mở link và tạo tổ chức.

   ```bash
   scp tools/nosa/install-new.sh root@<ip>:/tmp/
   ssh -t root@<ip> bash /tmp/install-new.sh <domain> <email-admin>
   ```

2. Chạy lại đúng lệnh trên để cài bot Trợ lý, Agent và `/viec/`.

3. Email qua Google Workspace: tạo app password cho tài khoản gửi
   (https://myaccount.google.com/apppasswords), rồi chạy script và dán mã khi
   được hỏi. Không gửi mã cho ai.

   ```bash
   scp tools/nosa/set-email.sh root@<ip>:/tmp/
   ssh -t root@<ip> bash /tmp/set-email.sh <tài-khoản-gửi> <email-nhận-thử>
   ```

4. Sao lưu hằng đêm lúc 2:00, giữ 7 bản ngày và 4 bản tuần trong
   `/opt/zulip/backups/daily/` và `weekly/`. Bản sao lưu nằm trên chính VPS,
   nên thỉnh thoảng tải một bản về máy.

   ```bash
   scp tools/nosa/backup.sh root@<ip>:/tmp/
   ssh -t root@<ip> bash /tmp/backup.sh install
   scp -r 'root@<ip>:/opt/zulip/backups/weekly' ~/Downloads/nosa-backup-<tên-vps>
   ```

5. Thêm một dòng vào `tools/nosa/vps.tsv` và một dòng `install` vào
   `docs/nosa/vps-log.md`, rồi commit.

Đổi mật khẩu trong `.env` sau lần cài đầu không có tác dụng: container chỉ chép
`.env` vào `/data/zulip-secrets.conf` khi khởi động lần đầu. `set-email.sh` đã
tự sửa file đó; mật khẩu khác thì phải sửa tay.
