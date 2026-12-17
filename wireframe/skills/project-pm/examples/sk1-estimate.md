# The estimate for SK-1 (the quality bar)

SK-1 has no history yet, so every entry uses `pm estimate`'s defaults (source `default`). WPs: WP-E1 (wfe, kind pipeline, the board), WP-M1 (wfs, kind case, the case), WP-L1 (pm, kind link, the link move).

## Where the numbers come from
- Per attempt `[O, M, P]` (optimistic, most likely, pessimistic), from the defaults table of `pm estimate`:
  - wfe: tokens 1.46M / 4.2M / 10.8M; member calls 40 / 140 / 400; PM calls 2 / 10 / 30; minutes 2 / 29 / 90. Source: WFE lab, 11 MS-1 board pipeline runs (2026-11-28 to 12-01): min / median / max.
  - wfs: tokens 0.1M / 0.5M / 2M; member calls 5 / 25 / 80; PM calls 2 / 6 / 20; minutes 2 / 10 / 40. Source: PM default, no measured runs.
  - pm: PM calls 2 / 5 / 15; minutes 5 / 15 / 30. Source: the PM's own reads.
- Attempts: jobs `[1,1,1]` + reworks `[0,1,2]` = O 1, M 2, P 3 (a `pm` WP: 1). Total = per attempt x attempts; E = (O + 4M + P) / 6 (PERT).

## Arithmetic for WP-E1
| unit | per attempt O / M / P | x attempts 1 / 2 / 3 | total O / M / P | E = (O + 4M + P) / 6 |
|---|---|---|---|---|
| tokens | 1.46M / 4.2M / 10.8M | 1 / 2 / 3 | 1.46M / 8.4M / 32.4M | (1.46 + 4 x 8.4 + 32.4) / 6 = 67.46 / 6 = 11.24M |
| member calls | 40 / 140 / 400 | 1 / 2 / 3 | 40 / 280 / 1200 | (40 + 1120 + 1200) / 6 = 393 |
| PM calls | 2 / 10 / 30 | 1 / 2 / 3 | 2 / 20 / 90 | (2 + 80 + 90) / 6 = 29 |
| minutes | 2 / 29 / 90 | 1 / 2 / 3 | 2 / 58 / 270 | (2 + 232 + 270) / 6 = 84 |

## The card (`pm estimate show`)
```
estimate (PERT expected, range O..P), per WP:
WP-E1 wfe pipeline  attempts 1..3  tokens 11.2M (1.46M..32.4M)  member calls 393 (40..1200)  PM calls 29 (2..90)  minutes 84 (2..270)  [no history: WFE lab, 11 MS-1 ...]
WP-M1 wfs case      attempts 1..3  tokens 1.68M (0.1M..6M)  member calls 74 (5..240)  PM calls 18 (2..60)  minutes 34 (2..120)  [no history: PM default ...]
WP-L1 pm link       attempts 1..1  PM calls 6 (2..15)  minutes 16 (5..30)  [the PM's own reads]
total expected: tokens 12.9M, member calls 468, PM calls 53, minutes 134
suggested caps: jobs 2, reworks 4, tokens 38.4M, member calls 1440, PM calls 165, minutes 420
money: no prices set (pm price set, on the PO's words)
the PM's own Claude tokens are not visible to a plugin: see /usage
```

WP-M1 and WP-L1 follow the same rules. Totals and caps:
- Totals: tokens 11.24 + 1.68 = 12.9M; member calls 393.3 + 74.2 = 467.5, shown 468; PM calls 28.7 + 18.3 + 6.2 = 53; minutes 84 + 33.7 + 15.8 = 133.5, shown 134.
- Caps = the sums of the P values: jobs 1 + 1 + 0 = 2; reworks 2 + 2 + 0 = 4; tokens 32.4 + 6.0 = 38.4M; member calls 1200 + 240 = 1440; PM calls 90 + 60 + 15 = 165; minutes 270 + 120 + 30 = 420.

## The message to the PO (Vietnamese)
> Đây là ước tính chi phí của kế hoạch SK-1, để bạn xem trước khi duyệt bước G3. Vài từ cần biết:
> - "Token" là đơn vị đếm chữ mà mô hình AI đọc và viết.
> - "Lệnh gọi MCP" là mỗi lần mình gọi WireFrame. Mỗi lần đều được tính vào gói MCP của bạn.
> - "Bước công cụ" là việc trợ lý bên trong ứng dụng tự làm. Nó tốn token, không phải lệnh gọi MCP.
> - "Trần" là mức tối đa mình được dùng. Sắp vượt trần thì mình dừng lại và hỏi bạn trước.
>
> Con số kỳ vọng của từng gói việc, kèm khoảng dao động (từ thấp nhất đến cao nhất có thể xảy ra):
> - WP-E1, bo mạch (WireFrameEDA): khoảng 11,2 triệu token (1,46 đến 32,4 triệu), 393 bước công cụ (40 đến 1.200), 29 lệnh gọi MCP (2 đến 90), 84 phút (2 đến 270).
> - WP-M1, vỏ hộp (WireFrameShape): khoảng 1,68 triệu token (0,1 đến 6 triệu), 74 bước công cụ (5 đến 240), 18 lệnh gọi MCP (2 đến 60), 34 phút (2 đến 120).
> - WP-L1, nối hai ứng dụng (phần của mình): khoảng 6 lệnh gọi MCP (2 đến 15), 16 phút (5 đến 30).
>
> Tổng kỳ vọng: khoảng 12,9 triệu token, 468 bước công cụ, 53 lệnh gọi MCP, 134 phút.
>
> Nguồn của các con số (bạn chưa có lịch sử dự án nào):
> - WP-E1 lấy từ 11 lần chạy thử WireFrameEDA trên bo MS-1 (28/11 đến 01/12/2026): thấp nhất, giữa và cao nhất.
> - WP-M1 và WP-L1 là mức mặc định của mình, chưa đo lần nào.
>
> Mình chưa có bảng giá của bạn, nên không đưa con số tiền. Bạn cho giá thì mình tính.
> Token của chính mình (Claude) thì plugin không thấy được; bạn xem trong `/usage`.
>
> Mình đề nghị các trần sau, bằng mức cao nhất của các gói cộng lại: 2 lượt việc, 4 lần làm lại, 38,4 triệu token, 1.440 bước công cụ, 165 lệnh gọi MCP, 420 phút.
> Bạn duyệt các trần này, hay muốn con số khác?

The bar: every number has its source; the caps are a proposal; no money figure.
