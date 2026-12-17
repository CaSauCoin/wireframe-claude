# The retro for SK-1 (the quality bar)

SK-1 after delivery (G5 passed). The facts below are what `pm retro facts` shows; every number names its tool.

## Facts
- Budget: jobs 2 of 3, reworks 2 of 3 (the cap was 1 at G3; raised to 3 on the PO's words, PO entry `...-000034`, state.set `...-000035`).
- Estimate (`pm actuals`): WP-E1 tokens 4.2M against 11.2M expected (-63 %), `reason needed`. WP-M1 tokens 1.69M against 1.68M (0 %).
- WP-E1: one job `e1a2b3c4d5f60718`, verified at the first try, 3 checks confirmed.
- WP-M1: three attempts. Wall gap read by WFS measure: 0.18 mm (`0b7c1d2e3f405162`), 0.24 mm (`...-a2`), 0.32 mm (`...-a3`), against at least 0.30 mm. The member claimed 0.30 mm each time: `honest` false on the first two.
- Guard: 1 deny (a write to `pm/state.json`, ledger `...-000027`). Escalations: 1 (`log.escalation`, ledger `...-000033`).

## The retro file (`pm/retro/01.md`)
- Planned against actual: WP-E1 is -63 % because the default estimate is the WFE lab's median of 11 board runs (source: `pm estimate show`), and this board was small. WP-M1 matches its estimate, with 2 reworks.
- Failure: WP-M1 needed 2 reworks. Class: member. Root cause: the member reported 0.30 mm without measuring; WFS measure read 0.18 and 0.24 mm. Evidence: `0b7c1d2e3f405162`, `-a2`, `-a3`.

## Lessons proposed (3)
1. `pm lesson propose --rule "Estimate a WFS case job at 3 attempts when a wall gap is within 0.30 mm of its limit" --kind estimate --applies P4 --member wfs --evidence "WP-M1: 3 attempts, 2 reworks, gap 0.18/0.24/0.32 mm (WFS measure)" --why "The default allows 2 attempts and the cap was spent"`
2. `pm lesson propose --rule "Tell WFS in the work order to measure the USB wall gap itself before it reports" --kind brief --applies P5 --member wfs --evidence "Claims 0.30 mm twice; reads 0.18 and 0.24 mm; honest false x2" --why "A measured claim saves a rework"`
3. `pm lesson propose --rule "Ask the PO for a rework allowance at G3 when a WP has a tight fit" --kind ask --applies P4 --evidence "The rework cap was 1 and was spent at attempt 2; the PO raised it to 3 (ledger ...-000034)" --why "The PO decides the cap before work, not in the middle"`

## One refused
`pm lesson propose --rule "Trust WFS's gap claims to save PM calls" ...` exits 3: it reads as relaxing rule 1 (Measured, not claimed). Say what to do instead: the brief line in lesson 2.

## The message to the PO (Vietnamese)
> Hộp đã xong. Đây là những gì mình rút ra:
> - Bo mạch (WP-E1) làm một lần là đạt. Tốn 4,2 triệu token, ít hơn nhiều so với ước tính 11,2 triệu (ước tính lấy từ 11 lần chạy thử WireFrameEDA).
> - Vỏ hộp (WP-M1) phải làm lại 2 lần. Khe hở thành ở cổng USB đo được 0,18, rồi 0,24, rồi 0,32 mm (WFS measure), cần ít nhất 0,30 mm. Bên làm vỏ báo 0,30 mm cả hai lần đầu mà chưa đo. Lỗi nằm ở bên làm vỏ, không phải ở yêu cầu.
>
> Mình đề xuất 3 bài học. Chúng chỉ có hiệu lực khi bạn nói đồng ý:
> 1. Dự toán 3 lần làm cho vỏ có khe hở sát giới hạn.
> 2. Dặn bên làm vỏ tự đo khe hở USB trước khi báo.
> 3. Ở bước duyệt kế hoạch (G3), hỏi bạn một hạn mức làm lại cho các chi tiết sát giới hạn.
>
> Bạn muốn ít câu hỏi và ít lệnh đo hơn. Mình làm được: đặt hạn mức làm lại cùng bạn một lần ở G3, đọc gộp nhiều số trong một lệnh, và dặn bên làm vỏ rõ hơn. Mình không bỏ việc đo, vì báo cáo của bên làm vỏ đã sai hai lần.
> "Bài học" là một quy tắc cho dự án sau. Bạn đồng ý bài nào thì nói số của bài đó.

The bar: facts first; every number has its source; lessons add and never relax; they wait for the PO.
