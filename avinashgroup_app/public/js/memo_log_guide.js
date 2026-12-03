// Step-by-step guide, in English and Nepali, on the Memo Log form ("Guide"
// button beside Save). Same look as buying_guide.js (Purchase Order etc.).
//
// Four tabs:
//   1. What is this?  - what a memo log is, how a memo is made, where this memo
//                       is in the flow (from its state) and the main fields;
//   2. Make a memo    - numbered steps, each with a drawing of that part of the
//                       real form, plus tips and things to avoid;
//   3. Approval       - who approves, what happens at each level, reject/amend,
//                       the approval box on the paper and the history table;
//   4. What next      - buttons that press the form's own buttons / actions.
//
// "Download PDF" sends the same content (all tabs, one after another) to
// frappe.render_pdf, i.e. wkhtmltopdf on the server. wkhtmltopdf has an old
// WebKit (no flex/grid, no CSS variables), so everything in the content is laid
// out with tables and plain colours; flex is used only in the dialog's own
// parts (hero, tabs, action cards), which the PDF leaves out.
//
// Always opens in English; the Nepali button switches for that dialog only.
// Loaded as doctype_js on Memo Log (hooks.py).
(() => {
	window.avinashgroup_app = window.avinashgroup_app || {};
	if (window.avinashgroup_app.memo_log_guide) return; // already loaded

	const BUTTON_LABEL = "📘 Guide / मार्गदर्शन";

	// Real screenshots of the form, by the drawing (MOCKS key) of the same part.
	// files: shown one under the other, in this order.
	// keep_mock: also show the drawing (the screenshots show only part of it).
	// PNG, not webp: wkhtmltopdf's old WebKit can't show webp in the PDF.
	const SHOT_DIR = "/assets/avinashgroup_app/images/memo_guide/";

	// Nepali font shipped with the app (Noto Sans Devanagari, SIL OFL - see
	// OFL.txt next to it). Put into the PDF itself, so the Nepali PDF is right on
	// a server without any Devanagari font installed.
	const FONT_DIR = "/assets/avinashgroup_app/fonts/noto_sans_devanagari/";
	const FONTS = [
		{ file: "NotoSansDevanagari-Regular.ttf", weight: "normal" },
		{ file: "NotoSansDevanagari-Bold.ttf", weight: "bold" },
	];
	const SHOTS = {
		list: { files: ["memo_list.png"] },
		top: { files: ["memo_basics.png"] },
		memo: { files: ["memo_text_fields.png"] },
		text: { files: ["memo_text_table.png", "memo_text_below.png"], keep_mock: true },
		preview: { files: ["memo_preview_tab.png"], keep_mock: true },
		toolbar_draft: { files: ["memo_actions.png"], width: 320 },
		approval_box: { files: ["memo_approval_box.png"] },
	};

	const STAGES = [
		{ key: "write", en: "Write", ne: "लेख्ने" },
		{ key: "save", en: "Save (Draft)", ne: "सेभ (ड्राफ्ट)" },
		{ key: "submit", en: "Submit for Approval", ne: "एप्रुभलमा पठाउने" },
		{ key: "approve", en: "Approvers approve", ne: "एप्रुभरले एप्रुभ" },
		{ key: "print", en: "Approved · Print", ne: "एप्रुभ · प्रिन्ट" },
	];

	// Which stage this memo is at, from its state. null when there is no form.
	function current_stage(frm) {
		if (!frm) return null;
		if (frm.is_new()) return "write";
		const state = frm.doc.workflow_state || "";
		if (frm.doc.docstatus === 1 || state === "Approved") return "print";
		if (frm.doc.docstatus === 0 && state && state !== "Draft") return "approve";
		return "submit"; // saved draft: next is Submit for Approval
	}

	const UI = {
		en: {
			tabs: ["What is this?", "Make a memo", "Approval", "What next"],
			made: "How a memo is made",
			flow: "Where this memo is",
			flow_pdf: "The steps of a memo",
			fields: "Fields that matter",
			steps: "Do this, step by step",
			tips: "Good to know",
			avoid: "Don't do this",
			approval: "How approval works",
			make: "What you can do from here",
			here: "You are here",
			not_now: "Not available at this stage",
			go: "Open",
			cont: "Continue",
			pdf: "Download PDF",
			on_form: "On the form",
			pdf_title: "Memo Log — User Guide",
		},
		ne: {
			tabs: ["यो के हो?", "मेमो बनाउने", "एप्रुभल", "अब के?"],
			made: "मेमो कसरी बन्छ",
			flow: "यो मेमो कहाँ छ",
			flow_pdf: "मेमोका चरणहरू",
			fields: "मुख्य फिल्डहरू",
			steps: "यसरी गर्नुहोस्",
			tips: "थाहा पाउनुहोस्",
			avoid: "यस्तो नगर्नुहोस्",
			approval: "एप्रुभल कसरी हुन्छ",
			make: "यहाँबाट के गर्न सकिन्छ",
			here: "तपाईं यहाँ",
			not_now: "अहिले यो चरणमा उपलब्ध छैन",
			go: "खोल्नुहोस्",
			cont: "अगाडि",
			pdf: "PDF डाउनलोड",
			on_form: "फारममा",
			pdf_title: "मेमो लग — प्रयोगकर्ता गाइड",
		},
	};

	// ---------------------------------------------------------------------
	// Drawings of the real form. Labels stay in English in both languages,
	// because the form itself is in English.
	// ---------------------------------------------------------------------
	const esc = (text) => frappe.utils.escape_html(text);

	// One field: label over an input box. mark = "req" (red *), "auto" (filled
	// by the system) or "hi" (the field this step is about).
	const field = (label, value = "", mark = "") => `<td class="mk-cell">
		<div class="mk-lbl">${esc(label)}${mark === "req" ? ' <span class="mk-req">*</span>' : ""}${
		mark === "auto" ? ' <span class="mk-auto">auto</span>' : ""}</div>
		<div class="mk-inp${mark === "hi" || mark === "req" ? " mk-hi" : ""}">${esc(value) || "&nbsp;"}</div></td>`;
	const empty = '<td class="mk-cell"></td>';
	const grid = (rows) => `<table class="mk-grid">${rows.map((r) => `<tr>${r.join("")}</tr>`).join("")}</table>`;
	const box = (title, inner) => `<div class="mk-box">${title ? `<div class="mk-title">${esc(title)}</div>` : ""}${inner}</div>`;
	const btn = (text, kind = "") => `<span class="mk-btn ${kind}">${esc(text)}</span>`;

	const MOCKS = {
		list: () => box("", `<table class="mk-bar"><tr>
			<td><b class="mk-h">Memo Log</b></td>
			<td class="mk-right">${btn("Memo Generator", "hi")} ${btn("+ Add Memo Log", "dark")}</td></tr></table>
			<table class="mk-list"><tr><th>Subject</th><th>Status</th><th>Memo No</th></tr>
			<tr><td>Approval for staff uniform</td><td><span class="mk-pill ok">Approved</span></td><td>MEMO-2026-00004</td></tr>
			<tr><td>Office repair work</td><td><span class="mk-pill wait">Pending Approval</span></td><td>MEMO-2026-00009</td></tr>
			<tr><td>New printer purchase</td><td><span class="mk-pill">Draft</span></td><td>MEMO-2026-00010</td></tr></table>`),

		top: () => box("Details", grid([
			[field("Memo No", "filled after save", "auto"), field("Date", "2026-12-02", "req")],
			[field("Memo Template", "Memo", "hi"), field("Miti", "2083-08-16", "auto")],
			[field("Company", "Nepal Gas Udhyog Pvt. Ltd.", "req"), field("Created By", "you@company.com", "hi")],
			[empty, field("Department", "Administration - NGI", "hi")],
		])),

		memo: () => box("Memo", grid([
			[field("Memo Heading", "Internal Memo"), field("To", "Managing Director"), field("From", "Administration")],
			[field("CC", "Accounts"), field("Subject", "Approval for staff uniform purchase", "req"), empty],
		])),

		text: () => box("", `<div class="mk-lbl">Text Above Table</div>
			<div class="mk-area">We request approval for the purchase of staff uniforms as below:</div>
			<table class="mk-grid"><tr>${field("Rows", "3")}${field("Columns", "4")}</tr></table>
			<table class="mk-cells">
				<tr class="mk-head"><td>S.N.</td><td>Item</td><td>Qty</td><td>Amount</td></tr>
				<tr><td>1</td><td>Shirt</td><td>40</td><td>48,000</td></tr>
				<tr><td>2</td><td>Trouser</td><td>40</td><td>56,000</td></tr></table>
			<div class="mk-note">Row 1 is the heading row.</div>
			<div class="mk-lbl">Text Below Table</div>
			<div class="mk-area">Kindly approve.</div>`),

		toolbar_draft: () => box("", `<table class="mk-bar"><tr>
			<td><b class="mk-h">Approval for staff uniform</b> <span class="mk-pill">Draft</span></td>
			<td class="mk-right">${btn("📘 Guide / मार्गदर्शन")} ${btn("Generate Memo", "blue")} ${btn("Actions ▾", "hi")} ${btn("Save", "dark")}</td>
			</tr></table>
			<table class="mk-bar"><tr><td></td><td class="mk-right"><div class="mk-menu">
				<div class="mk-menu-item hi">Submit for Approval</div></div></td></tr></table>`),

		preview: () => box("", `<table class="mk-tabs"><tr><td class="on">Memo Preview</td><td>Details</td></tr></table>
			<div class="mk-paper">
				<div class="mk-paper-h">Nepal Gas Udhyog Pvt. Ltd.</div>
				<div class="mk-paper-t">Internal Memo</div>
				<table class="mk-kv"><tr><td>To: Managing Director</td><td class="mk-right">Date: 2083-08-16</td></tr>
				<tr><td>From: Administration</td><td class="mk-right">Ref: MEMO-2026-00010</td></tr>
				<tr><td colspan="2"><b>Subject: Approval for staff uniform purchase</b></td></tr></table>
				<div class="mk-lines"></div><div class="mk-lines short"></div>
			</div>`),

		approver_bar: () => box("", `<table class="mk-bar"><tr>
			<td><b class="mk-h">Approval for staff uniform</b> <span class="mk-pill wait">Pending Approval</span></td>
			<td class="mk-right">${btn("Generate Memo", "blue")} ${btn("Actions ▾", "hi")}</td></tr></table>
			<div class="mk-banner">✔ Level 1 → <b>Level 2 (current)</b><br>Your approval is required at Level 2.</div>
			<table class="mk-bar"><tr><td></td><td class="mk-right"><div class="mk-menu">
				<div class="mk-menu-item hi">Approve</div><div class="mk-menu-item">Reject</div></div></td></tr></table>`),

		approval_box: () => box("", `<div class="mk-note">Bottom of the printed memo</div>
			<table class="mk-sign">
				<tr><th>Requested By</th><th>Checked By</th><th>Approved By</th></tr>
				<tr><td>Hari Sharma</td><td>Ram Sapkota</td><td>Prakash Giri</td></tr>
				<tr class="mk-sign-line"><td></td><td></td><td></td></tr>
				<tr><td>Requested On: 2083-08-16</td><td>Approved On: 2083-08-17</td><td class="mk-wait">Pending Review</td></tr>
			</table>`),

		history: () => box("Approval History", `<table class="mk-list">
			<tr><th>Action</th><th>By</th><th>On</th></tr>
			<tr><td>Submitted for Approval</td><td>hari@company.com</td><td>2026-12-02 10:15</td></tr>
			<tr><td>Approved (Level 1)</td><td>ram@company.com</td><td>2026-12-03 09:40</td></tr>
			<tr><td>Approved (Final)</td><td>prakash@company.com</td><td>2026-12-03 14:05</td></tr></table>`),
	};

	// **text** renders bold - the buttons and fields to look for on the screen.
	const GUIDE = {
		en: {
			title: "Memo Log",
			tagline: "Write a memo and get it approved",
			about:
				"A Memo Log is an office memo kept in the system: who it is to, the subject, the text and an optional table. After it is saved it goes to the approvers one by one. When the last approver approves, the memo is final and the printed paper shows who approved it and when.",
			made: [
				["Template", "A **Memo Template** fills the heading, text and table"],
				["Form", "You complete the **Memo Log** form and **Save**"],
				["Preview", "The **Memo Preview** tab shows the paper as it will print"],
				["Paper", "**Generate Memo** gives the final paper to **Print** or **Download PDF**"],
			],
			fields: [
				["Memo Template", "a ready memo layout — fills the heading, text and table for you"],
				["Date / Miti", "memo date; Miti (Nepali date) fills itself from Date, and Date from Miti"],
				["Created By", "who asks for the memo — prints as “Requested By”"],
				["Department", "with Created By, decides who approves"],
				["Subject", "required — one line about what the memo is for"],
				["Table", "Rows × Columns; row 1 is the heading row"],
			],
			steps: [
				["Start a new memo", "Open the **Memo Log** list. Press **Memo Generator** to fill a memo with a live preview, or press **+ Add Memo Log** to open an empty form.", "list"],
				["Fill the details", "Pick a **Memo Template** — the memo text and table fill themselves. Choose the **Company** and the **Date** (the **Miti** fills itself). Check **Created By** and pick your **Department**: these two decide who approves.", "top"],
				["Write the memo", "Fill **Memo Heading**, **To**, **From**, **CC** and **Subject** (required). The template has already put in its text — change it as needed.", "memo"],
				["Text and table", "Write in **Text Above Table** and **Text Below Table**. Need a table? Set **Rows** and **Columns**, then type in the cells. Row 1 is the heading. Set Rows to 0 for no table.", "text"],
				["Save and check the paper", "Press **Save**. The form opens on the **Memo Preview** tab: check the paper exactly as it will print. To change something, go to **Details**, edit, and **Save** again.", "preview"],
				["Send for approval", "Press **Actions ▸ Submit for Approval**. The status becomes **Pending Approval** and the first approver gets an email with the memo PDF. From now on the memo can't be edited.", "toolbar_draft"],
			],
			tips: [
				"**Generate Memo** shows the paper with **Print** and **Download PDF** buttons at any time.",
				"The Miti date picker works both ways: pick a Nepali date and the English Date fills itself.",
				"Saved but not sent yet? It stays a **Draft** — you can still edit it.",
			],
			avoid: [
				"Don't leave **Department** empty — then no approval rule can match.",
				"Don't send for approval before checking the **Memo Preview** — after sending it can't be edited.",
				"Don't make a new memo to fix a sent one — **Reject** it, then **Amend**, so the history stays together.",
			],
			approval_intro:
				"Who approves is set by your admin in the **Memo Log approval settings**. A rule there matches the memo's **Created By** and **Department**, and lists the approvers in order: Level 1, Level 2 and so on. The memo goes to them one at a time.",
			approval: [
				["Submitted", "After **Submit for Approval** the memo is **Pending Approval** and locked. The Level 1 approver gets an email with the memo PDF and a link to the memo."],
				["Each approver", "The approver opens the memo from the email, reads the **Memo Preview**, then presses **Actions ▸ Approve** — or **Reject** and writes the reason. The yellow banner shows the levels and whose turn it is. Only the approver of the current level can act.", "approver_bar"],
				["Next level", "After an approval the memo moves to the next level, and that approver gets the email. This repeats until the last level."],
				["Approved", "After the last approver the memo is **Approved** and final. If your admin turned on the final email, it goes out with the final PDF."],
				["Rejected", "A rejected memo is cancelled. To fix it, open it and press **Amend**: a new draft copy opens. Correct it, save and **Submit for Approval** again."],
				["On the paper", "The approval box at the bottom of the memo has a column for each approver. It shows **Pending Review** until that person approves, then **Approved On** with the Nepali date. **Requested By** shows the date it was sent.", "approval_box"],
				["Who did what", "The **Approval History** table at the bottom of the form lists every step: who sent, approved or rejected the memo, and when.", "history"],
			],
			approval_tips: [
				"No rule matches your **Created By** + **Department**? Ask your admin to add one before you send the memo.",
				"Approvers who can't see the memo: the memo is shared with them automatically when it reaches their level — open it from the email link.",
			],
			actions: [
				{ icon: "🚀", run: "submit", tag: "Next", title: "Submit for Approval", text: "Send this memo to the first approver." },
				{ icon: "✅", run: "approve", title: "Approve", text: "You are the approver at this level? Approve the memo." },
				{ icon: "👁️", run: "preview", title: "See the paper", text: "Open the **Memo Preview** tab." },
				{ icon: "🖨️", run: "generate", title: "Print / PDF", text: "Show the final paper with **Print** and **Download PDF**." },
				{ icon: "🧩", run: "generator", title: "Memo Generator", text: "Make another memo from a template, with a live preview." },
			],
		},
		ne: {
			title: "मेमो लग",
			tagline: "मेमो लेख्नुहोस् र एप्रुभ गराउनुहोस्",
			about:
				"मेमो लग भनेको सिस्टममा राखिने अफिस मेमो हो: कसलाई, विषय, लेख र चाहिए टेबल। सेभ गरेपछि यो एक-एक गरी एप्रुभरकहाँ जान्छ। अन्तिम एप्रुभरले एप्रुभ गरेपछि मेमो फाइनल हुन्छ र प्रिन्टमा कसले, कहिले एप्रुभ गर्‍यो देखिन्छ।",
			made: [
				["टेम्प्लेट", "**Memo Template** ले हेडिङ, लेख र टेबल भर्छ"],
				["फारम", "तपाईं **Memo Log** फारम पूरा गरेर **Save** गर्नुहुन्छ"],
				["प्रिभ्यू", "**Memo Preview** ट्याबमा प्रिन्टमा जस्तै पेपर देखिन्छ"],
				["पेपर", "**Generate Memo** ले **Print** वा **Download PDF** का लागि फाइनल पेपर दिन्छ"],
			],
			fields: [
				["Memo Template", "तयारी मेमो ढाँचा — हेडिङ, लेख र टेबल आफैँ भरिन्छ"],
				["Date / Miti", "मेमोको मिति; Date राखे Miti (नेपाली मिति) आफैँ आउँछ, Miti राखे Date"],
				["Created By", "मेमो माग्ने व्यक्ति — “Requested By” मा प्रिन्ट हुन्छ"],
				["Department", "Created By सँगै, कसले एप्रुभ गर्ने तय गर्छ"],
				["Subject", "अनिवार्य — मेमो केका लागि हो, एक लाइनमा"],
				["Table", "Rows × Columns; पहिलो रो हेडिङ हो"],
			],
			steps: [
				["नयाँ मेमो सुरु गर्नुहोस्", "**Memo Log** लिस्ट खोल्नुहोस्। लाइभ प्रिभ्यूसहित भर्न **Memo Generator** थिच्नुहोस्, वा खाली फारमका लागि **+ Add Memo Log** थिच्नुहोस्।", "list"],
				["विवरण भर्नुहोस्", "**Memo Template** छान्नुहोस् — मेमोको लेख र टेबल आफैँ भरिन्छ। **Company** र **Date** छान्नुहोस् (**Miti** आफैँ आउँछ)। **Created By** जाँचेर आफ्नो **Department** छान्नुहोस्: यी दुईले एप्रुभर तय गर्छन्।", "top"],
				["मेमो लेख्नुहोस्", "**Memo Heading**, **To**, **From**, **CC** र **Subject** (अनिवार्य) भर्नुहोस्। टेम्प्लेटले राखेको लेख चाहिएअनुसार बदल्नुहोस्।", "memo"],
				["लेख र टेबल", "**Text Above Table** र **Text Below Table** मा लेख्नुहोस्। टेबल चाहिन्छ? **Rows** र **Columns** राखेर कोठामा टाइप गर्नुहोस्। पहिलो रो हेडिङ हो। टेबल नचाहिए Rows ० राख्नुहोस्।", "text"],
				["सेभ गरेर पेपर जाँच्नुहोस्", "**Save** थिच्नुहोस्। फारम **Memo Preview** ट्याबमा खुल्छ: प्रिन्टमा जस्तै पेपर जाँच्नुहोस्। केही बदल्नुपरे **Details** मा गएर सच्याउनुहोस् र फेरि **Save** गर्नुहोस्।", "preview"],
				["एप्रुभलमा पठाउनुहोस्", "**Actions ▸ Submit for Approval** थिच्नुहोस्। स्टाटस **Pending Approval** हुन्छ र पहिलो एप्रुभरलाई मेमोको PDF सहित इमेल जान्छ। अब मेमो बदल्न मिल्दैन।", "toolbar_draft"],
			],
			tips: [
				"**Generate Memo** ले जुनसुकै बेला **Print** र **Download PDF** बटनसहित पेपर देखाउँछ।",
				"Miti को डेट पिकर दुवैतिर चल्छ: नेपाली मिति छाने अंग्रेजी Date आफैँ आउँछ।",
				"सेभ गरेको तर नपठाएको मेमो **Draft** मै रहन्छ — अझै बदल्न मिल्छ।",
			],
			avoid: [
				"**Department** खाली नछोड्नुहोस् — नत्र कुनै एप्रुभल नियम मिल्दैन।",
				"**Memo Preview** नहेरी एप्रुभलमा नपठाउनुहोस् — पठाएपछि बदल्न मिल्दैन।",
				"पठाइसकेको मेमो सच्याउन नयाँ मेमो नबनाउनुहोस् — **Reject** गरेर **Amend** गर्नुहोस्, ताकि इतिहास एकै ठाउँ रहोस्।",
			],
			approval_intro:
				"कसले एप्रुभ गर्ने भन्ने एडमिनले **Memo Log approval settings** मा राख्छन्। त्यहाँको नियम मेमोको **Created By** र **Department** सँग मिल्छ, र एप्रुभरहरू क्रमैसँग राखिएका हुन्छन्: Level 1, Level 2 आदि। मेमो उनीहरूकहाँ एक-एक गरी जान्छ।",
			approval: [
				["पठाइयो", "**Submit for Approval** पछि मेमो **Pending Approval** हुन्छ र लक हुन्छ। Level 1 का एप्रुभरलाई मेमोको PDF र लिंकसहित इमेल जान्छ।"],
				["हरेक एप्रुभर", "एप्रुभरले इमेलबाट मेमो खोलेर **Memo Preview** पढ्छन्, अनि **Actions ▸ Approve** थिच्छन् — वा **Reject** थिचेर कारण लेख्छन्। पहेँलो ब्यानरमा लेभल र कसको पालो हो देखिन्छ। हालको लेभलका एप्रुभरले मात्र गर्न मिल्छ।", "approver_bar"],
				["अर्को लेभल", "एप्रुभ भएपछि मेमो अर्को लेभलमा जान्छ र ती एप्रुभरलाई इमेल जान्छ। अन्तिम लेभलसम्म यसै हुन्छ।"],
				["एप्रुभ भयो", "अन्तिम एप्रुभरपछि मेमो **Approved** भई फाइनल हुन्छ। एडमिनले अन्तिम इमेल खोलेको भए फाइनल PDF सहित इमेल जान्छ।"],
				["रिजेक्ट भयो", "रिजेक्ट भएको मेमो क्यान्सिल हुन्छ। सच्याउन मेमो खोलेर **Amend** थिच्नुहोस्: नयाँ ड्राफ्ट कपी खुल्छ। सच्याएर सेभ गर्नुहोस् र फेरि **Submit for Approval** गर्नुहोस्।"],
				["पेपरमा", "मेमोको तल एप्रुभल बक्समा हरेक एप्रुभरको कोलम हुन्छ। एप्रुभ नगरेसम्म **Pending Review**, एप्रुभपछि नेपाली मितिसहित **Approved On** देखिन्छ। **Requested By** मुनि पठाएको मिति देखिन्छ।", "approval_box"],
				["कसले के गर्‍यो", "फारमको तल **Approval History** टेबलमा हरेक चरण देखिन्छ: कसले पठायो, एप्रुभ वा रिजेक्ट गर्‍यो, र कहिले।", "history"],
			],
			approval_tips: [
				"तपाईंको **Created By** + **Department** सँग कुनै नियम मिलेन? मेमो पठाउनुअघि एडमिनलाई नियम थप्न भन्नुहोस्।",
				"एप्रुभरले मेमो देख्न सकेनन्? आफ्नो लेभलमा पुगेपछि मेमो आफैँ सेयर हुन्छ — इमेलको लिंकबाट खोल्नुहोस्।",
			],
			actions: [
				{ icon: "🚀", run: "submit", tag: "अर्को", title: "एप्रुभलमा पठाउनुहोस्", text: "यो मेमो पहिलो एप्रुभरलाई पठाउनुहोस्।" },
				{ icon: "✅", run: "approve", title: "एप्रुभ गर्नुहोस्", text: "यो लेभलको एप्रुभर तपाईं हो? मेमो एप्रुभ गर्नुहोस्।" },
				{ icon: "👁️", run: "preview", title: "पेपर हेर्नुहोस्", text: "**Memo Preview** ट्याब खोल्नुहोस्।" },
				{ icon: "🖨️", run: "generate", title: "प्रिन्ट / PDF", text: "**Print** र **Download PDF** सहित फाइनल पेपर हेर्नुहोस्।" },
				{ icon: "🧩", run: "generator", title: "Memo Generator", text: "टेम्प्लेटबाट लाइभ प्रिभ्यूसहित अर्को मेमो बनाउनुहोस्।" },
			],
		},
	};

	// How each "What next" card acts. Returns a function, or null when it is not
	// available right now.
	const workflow_item = (frm, label) => {
		const item = $(frm.page.wrapper)
			.find(".actions-btn-group .dropdown-menu a, .actions-btn-group .dropdown-menu .dropdown-item")
			.filter((_, el) => $(el).text().trim() === __(label))
			.first();
		return item.length ? () => item.trigger("click") : null;
	};
	const ACTIONS = {
		submit: (frm) => workflow_item(frm, "Submit for Approval"),
		approve: (frm) => workflow_item(frm, "Approve"),
		preview: (frm) => (frm.is_new() || !frm.fields_dict.preview_tab ? null : () => frm.scroll_to_field("memo_preview")),
		generate: (frm) => {
			const b = frm.custom_buttons && frm.custom_buttons[__("Generate Memo")];
			return b ? () => b.trigger("click") : null;
		},
		generator: () => () => frappe.set_route("memo-generator"),
	};

	const NEPALI_DIGITS = "०१२३४५६७८९";
	const digits = (n, lang) => (lang === "ne" ? String(n).replace(/\d/g, (d) => NEPALI_DIGITS[d]) : String(n));
	const rich = (text) => esc(text).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");

	// Content styles: used on screen and in the PDF, so tables and plain colours only.
	const CONTENT_STYLE = `
		.mg-guide { font-size: 14px; color: #1f2937; }
		.mg-guide b { font-weight: 600; color: #111827; }
		.mg-label { font-size: 11px; font-weight: 700; letter-spacing: .07em; text-transform: uppercase; color: #6b7280; margin: 0 0 10px; }
		.mg-about { font-size: 15px; line-height: 1.7; margin: 0 0 20px; }
		.mg-sec { margin-bottom: 22px; }

		.mg-flow { width: 100%; border-collapse: collapse; table-layout: fixed; margin-bottom: 20px; }
		.mg-flow td { text-align: center; vertical-align: top; padding: 0 4px; }
		.mg-dot { display: inline-block; width: 34px; height: 34px; line-height: 34px; border-radius: 50%; font-weight: 700;
			background: #f1f5f9; border: 2px solid #e2e8f0; color: #475569; }
		.mg-flow .done .mg-dot { border-color: #86c49a; color: #15803d; }
		.mg-flow .current .mg-dot { background: #15803d; border-color: #15803d; color: #fff; }
		.mg-flow-name { font-size: 12.5px; font-weight: 600; margin-top: 4px; line-height: 1.3; }
		.mg-flow .current .mg-flow-name { color: #166534; }
		.mg-flow td.arrow { width: 22px; color: #94a3b8; padding-top: 8px; font-weight: 700; }
		.mg-chip { display: inline-block; font-size: 10.5px; font-weight: 700; border-radius: 999px; padding: 1px 8px; background: #dcfce7; color: #166534; }
		.mg-made td { background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 10px; padding: 10px; text-align: left; font-size: 13px; line-height: 1.5; }
		.mg-made td.arrow { background: none; border: 0; text-align: center; }
		.mg-made .mg-made-t { font-weight: 700; color: #166534; margin-bottom: 3px; }

		.mg-fields { width: 100%; border-collapse: separate; border-spacing: 8px; margin: -8px; }
		.mg-fields td { width: 50%; background: #f8fafc; border-radius: 10px; padding: 9px 12px; vertical-align: top; line-height: 1.45; }
		.mg-fields td span { color: #6b7280; }

		/* one block per step: wkhtmltopdf ignores page-break-inside on table rows,
		   but honours it on a div, so a step's title and pictures stay on one page */
		.mg-steps { margin-bottom: 18px; }
		.mg-step { padding-bottom: 22px; page-break-inside: avoid; }
		.mg-step-t { width: 100%; border-collapse: collapse; }
		.mg-step-t td { vertical-align: top; padding: 0; }
		.mg-step-t td.mg-num-cell { width: 50px; }
		.mg-num { width: 34px; height: 34px; line-height: 34px; border-radius: 50%; text-align: center; font-weight: 700; font-size: 15px;
			color: #fff; background: #15803d; }
		.mg-step-h { margin: 6px 0 4px; font-size: 15.5px; font-weight: 700; color: #111827; }
		.mg-step-p { margin: 0; color: #4b5563; line-height: 1.65; }
		.mg-ref { margin-top: 10px; page-break-inside: avoid; }
		.mg-shot { margin-bottom: 8px; }
		.mg-shot img { display: block; max-width: 100%; border: 1px solid #d1d5db; border-radius: 8px; }
		.mg-ref-lbl { font-size: 11px; font-weight: 700; color: #15803d; margin-bottom: 4px; letter-spacing: .05em; text-transform: uppercase; }

		.mg-cards { width: 100%; border-collapse: separate; border-spacing: 12px 0; margin: 0 -12px; }
		.mg-cards td { width: 50%; vertical-align: top; border-radius: 12px; padding: 13px 16px; border: 1px solid; }
		.mg-cards ul { margin: 0; padding-left: 18px; } .mg-cards li { margin: 4px 0; line-height: 1.55; }
		.mg-cards .tips { background: #f0f9ff; border-color: #bae6fd; color: #0c4a6e; }
		.mg-cards .avoid { background: #fff7ed; border-color: #fed7aa; color: #7c2d12; }
		.mg-cards .tips b { color: #0c4a6e; } .mg-cards .avoid b { color: #7c2d12; }
		.mg-cards .mg-label { color: inherit; }
		.mg-intro { background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 12px; padding: 13px 16px; line-height: 1.65; margin-bottom: 18px; }

		/* drawings of the form */
		.mk-box { border: 1px solid #d1d5db; border-radius: 10px; padding: 10px 12px; background: #fff; max-width: 760px; font-size: 12px; color: #1f2937; }
		.mk-title { font-weight: 700; font-size: 13px; margin-bottom: 6px; }
		.mk-grid { width: 100%; border-collapse: separate; border-spacing: 8px 4px; table-layout: fixed; }
		.mk-cell { vertical-align: top; }
		.mk-lbl { font-size: 11px; color: #4b5563; margin-bottom: 3px; }
		.mk-req { color: #ef4444; }
		.mk-auto { font-size: 9.5px; background: #e0f2fe; color: #0369a1; border-radius: 4px; padding: 0 4px; }
		.mk-inp { background: #f3f4f6; border-radius: 6px; padding: 5px 8px; min-height: 16px; font-size: 12px; color: #111827; overflow: hidden; white-space: nowrap; }
		.mk-inp.mk-hi { box-shadow: 0 0 0 2px #22c55e; background: #f0fdf4; }
		.mk-area { background: #f3f4f6; border-radius: 6px; padding: 7px 8px; margin: 0 8px 8px; font-size: 12px; }
		.mk-box > .mk-lbl { margin-left: 8px; }
		.mk-note { font-size: 11px; color: #6b7280; margin: 2px 8px 8px; font-style: italic; }
		.mk-cells { border-collapse: collapse; margin: 4px 8px; }
		.mk-cells td { border: 1px solid #d1d5db; padding: 3px 10px; font-size: 11.5px; }
		.mk-cells .mk-head td { background: #f3f4f6; font-weight: 700; }
		.mk-bar { width: 100%; border-collapse: collapse; }
		.mk-bar td { padding: 3px 2px; vertical-align: middle; }
		.mk-right { text-align: right; }
		.mk-h { font-size: 14px; }
		.mk-btn { display: inline-block; border-radius: 6px; padding: 4px 10px; font-size: 11.5px; font-weight: 600; background: #f3f4f6; color: #111827; margin-left: 4px; }
		.mk-btn.dark { background: #171717; color: #fff; }
		.mk-btn.blue { background: #2563eb; color: #fff; }
		.mk-btn.hi { box-shadow: 0 0 0 2px #22c55e; }
		.mk-pill { display: inline-block; border-radius: 999px; padding: 1px 8px; font-size: 10.5px; background: #f3f4f6; color: #4b5563; margin-left: 6px; }
		.mk-pill.ok { background: #dcfce7; color: #166534; } .mk-pill.wait { background: #fef3c7; color: #92400e; }
		.mk-menu { display: inline-block; text-align: left; border: 1px solid #e5e7eb; border-radius: 8px; padding: 4px; background: #fff;
			box-shadow: 0 4px 12px rgba(0,0,0,.08); min-width: 160px; }
		.mk-menu-item { padding: 4px 10px; border-radius: 5px; font-size: 12px; }
		.mk-menu-item.hi { background: #f0fdf4; box-shadow: inset 0 0 0 2px #22c55e; font-weight: 600; }
		.mk-list { width: 100%; border-collapse: collapse; margin-top: 6px; }
		.mk-list th { text-align: left; font-size: 11px; color: #6b7280; font-weight: 600; border-bottom: 1px solid #e5e7eb; padding: 4px 6px; }
		.mk-list td { font-size: 12px; border-bottom: 1px solid #f3f4f6; padding: 5px 6px; }
		.mk-tabs { border-collapse: collapse; margin-bottom: 8px; }
		.mk-tabs td { padding: 4px 12px; font-size: 12px; color: #6b7280; border-bottom: 2px solid #e5e7eb; }
		.mk-tabs td.on { color: #111827; font-weight: 700; border-bottom-color: #22c55e; }
		.mk-paper { border: 1px solid #e5e7eb; padding: 10px 16px; max-width: 460px; margin: 0 auto; background: #fff; }
		.mk-paper-h { text-align: center; font-weight: 700; font-size: 13px; }
		.mk-paper-t { text-align: center; font-size: 11.5px; text-decoration: underline; margin: 2px 0 8px; }
		.mk-kv { width: 100%; border-collapse: collapse; } .mk-kv td { font-size: 11px; padding: 1px 0; }
		.mk-lines { height: 7px; background: #e5e7eb; border-radius: 3px; margin: 8px 0 0; }
		.mk-lines.short { width: 60%; margin-top: 5px; }
		.mk-banner { background: #fef9c3; border: 1px solid #fde68a; color: #854d0e; border-radius: 8px; padding: 7px 10px; margin: 6px 0; font-size: 12px; }
		.mk-banner b { color: #a16207; }
		.mk-sign { width: 100%; border-collapse: collapse; table-layout: fixed; }
		.mk-sign th, .mk-sign td { border: 1px solid #9ca3af; padding: 4px 6px; font-size: 11.5px; text-align: center; }
		.mk-sign th { background: #f3f4f6; }
		.mk-sign-line td { height: 22px; }
		.mk-wait { color: #92400e; font-weight: 600; }
	`;

	// Dialog-only styles (hero, tabs, action cards): never in the PDF.
	const SCREEN_STYLE = `
		.mg-dialog { background: #fff; color: #1f2937; }
		.mg-hero { display: flex; align-items: center; gap: 16px; padding: 18px 20px; border-radius: 16px; margin-bottom: 14px; background: #166534; color: #fff; }
		.mg-hero-icon { flex: none; width: 54px; height: 54px; border-radius: 14px; display: flex; align-items: center; justify-content: center;
			font-size: 28px; background: rgba(255,255,255,.18); }
		.mg-hero h2 { margin: 0; font-size: 22px; font-weight: 700; color: #fff; line-height: 1.25; }
		.mg-hero p { margin: 3px 0 0; font-size: 14px; color: rgba(255,255,255,.88); }
		.mg-hero-right { margin-left: auto; flex: none; display: flex; gap: 8px; align-items: center; }
		.mg-lang { display: inline-flex; background: rgba(255,255,255,.16); border-radius: 999px; padding: 3px; }
		.mg-lang button { border: 0; background: transparent; color: #fff; padding: 5px 14px; border-radius: 999px; font-weight: 600; font-size: 13px; }
		.mg-lang button.active { background: #fff; color: #166534; }
		.mg-pdf { border: 0; border-radius: 999px; padding: 7px 14px; font-weight: 600; font-size: 13px; background: #fff; color: #166534; }
		.mg-pdf:disabled { opacity: .6; }
		.mg-tabs { display: flex; gap: 8px; margin-bottom: 18px; border-bottom: 1px solid #e5e7eb; flex-wrap: wrap; }
		.mg-tab { border: 0; background: transparent; padding: 10px 14px 12px; font-weight: 600; font-size: 14px; color: #6b7280;
			border-bottom: 3px solid transparent; margin-bottom: -1px; display: inline-flex; align-items: center; gap: 8px; }
		.mg-tab-n { width: 22px; height: 22px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
			font-size: 12px; background: #eef0f3; color: #6b7280; }
		.mg-tab.active { color: #166534; border-bottom-color: #16a34a; }
		.mg-tab.active .mg-tab-n { background: #15803d; color: #fff; }
		.mg-shot img { cursor: zoom-in; }
		.mg-pane { display: none; } .mg-pane.active { display: block; }
		.mg-actions { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 12px; }
		.mg-action { display: flex; flex-direction: column; gap: 8px; padding: 16px; border-radius: 14px; border: 1px solid #e5e7eb; background: #fff; }
		.mg-action-top { display: flex; align-items: center; gap: 10px; }
		.mg-action-icon { width: 40px; height: 40px; border-radius: 12px; display: flex; align-items: center; justify-content: center; font-size: 20px; background: #f0fdf4; }
		.mg-action h4 { margin: 0; font-size: 15px; font-weight: 700; color: #111827; }
		.mg-action .mg-chip { margin-left: auto; }
		.mg-action p { margin: 0; color: #6b7280; line-height: 1.55; flex: 1; }
		.mg-action button { align-self: flex-start; border: 0; border-radius: 10px; padding: 8px 16px; font-weight: 600; font-size: 13.5px; color: #fff; background: #15803d; }
		.mg-action.off { background: #f8fafc; }
		.mg-action.off .mg-action-icon { filter: grayscale(1); }
		.mg-off { font-size: 12.5px; color: #94a3b8; font-weight: 600; }
		.mg-foot { display: flex; justify-content: flex-end; margin-top: 18px; }
		.mg-foot button { border: 1px solid #e5e7eb; background: #fff; border-radius: 10px; padding: 7px 16px; font-weight: 600; color: #166534; }
		@media (max-width: 760px) {
			.mg-hero { flex-wrap: wrap; } .mg-hero-right { margin-left: 0; }
			.mg-fields td, .mg-cards td { display: block; width: auto; }
		}
	`;

	// The guide's content as sections [heading, html]. frm is null in the PDF.
	function sections(lang, frm, images) {
		const text = GUIDE[lang];
		const ui = UI[lang];
		const list = (items) => `<ul>${items.map((item) => `<li>${rich(item)}</li>`).join("")}</ul>`;
		// images: {file: data URL} for the PDF; on screen the files are linked.
		const ref = (mock) => {
			if (!mock) return "";
			const shot = SHOTS[mock];
			let html = "";
			if (shot) {
				const style = shot.width ? ` style="max-width:${shot.width}px"` : "";
				shot.files.forEach((file) => {
					const src = (images && images[file]) || SHOT_DIR + file;
					html += `<div class="mg-shot"><img src="${src}" alt=""${style} data-full="${SHOT_DIR + file}"></div>`;
				});
			}
			if (!shot || shot.keep_mock) html += MOCKS[mock]();
			return `<div class="mg-ref"><div class="mg-ref-lbl">${ui.on_form}</div>${html}</div>`;
		};
		const numbered = (rows) => `<div class="mg-steps">${rows
			.map(([title, body, mock], i) => `<div class="mg-step"><table class="mg-step-t"><tr>
				<td class="mg-num-cell"><div class="mg-num">${digits(i + 1, lang)}</div></td>
				<td><div class="mg-step-h">${rich(title)}</div><p class="mg-step-p">${rich(body)}</p>${ref(mock)}</td>
				</tr></table></div>`)
			.join("")}</div>`;
		const cards = (tips, avoid) => `<table class="mg-cards"><tr>
			<td class="tips"><div class="mg-label">${ui.tips}</div>${list(tips)}</td>
			${avoid ? `<td class="avoid"><div class="mg-label">${ui.avoid}</div>${list(avoid)}</td>` : "<td style='border:0'></td>"}</tr></table>`;

		// 1 - what is this
		const stage = current_stage(frm);
		const stage_index = STAGES.findIndex((s) => s.key === stage);
		const flow_cells = STAGES.map((s, i) => {
			const cls = i === stage_index ? "current" : i < stage_index ? "done" : "";
			const chip = i === stage_index ? `<div><span class="mg-chip">${ui.here}</span></div>` : "";
			return `<td class="${cls}"><span class="mg-dot">${i < stage_index ? "✔" : digits(i + 1, lang)}</span>
				<div class="mg-flow-name">${esc(s[lang])}</div>${chip}</td>`;
		}).join('<td class="arrow">→</td>');
		const made_cells = text.made
			.map(([t, body]) => `<td><div class="mg-made-t">${esc(t)}</div>${rich(body)}</td>`)
			.join('<td class="arrow">→</td>');
		const field_rows = [];
		for (let i = 0; i < text.fields.length; i += 2) {
			field_rows.push(`<tr>${text.fields.slice(i, i + 2)
				.map(([name, meaning]) => `<td><b>${esc(name)}</b> — <span>${esc(meaning)}</span></td>`).join("")}</tr>`);
		}
		const about = `
			<p class="mg-about">${rich(text.about)}</p>
			<div class="mg-sec"><div class="mg-label">${ui.made}</div>
				<table class="mg-flow mg-made"><tr>${made_cells}</tr></table></div>
			<div class="mg-sec"><div class="mg-label">${frm ? ui.flow : ui.flow_pdf}</div>
				<table class="mg-flow"><tr>${flow_cells}</tr></table></div>
			<div class="mg-label">${ui.fields}</div>
			<table class="mg-fields">${field_rows.join("")}</table>`;

		// 2 - make a memo
		const make = `<div class="mg-label">${ui.steps}</div>${numbered(text.steps)}${cards(text.tips, text.avoid)}`;

		// 3 - approval
		const approval = `<div class="mg-intro">${rich(text.approval_intro)}</div>
			<div class="mg-label">${ui.approval}</div>${numbered(text.approval)}${cards(text.approval_tips, null)}`;

		return [
			[ui.tabs[0], about],
			[ui.tabs[1], make],
			[ui.tabs[2], approval],
		];
	}

	function actions_html(lang, frm) {
		const ui = UI[lang];
		const cards = GUIDE[lang].actions
			.map((action, i) => {
				const run = ACTIONS[action.run](frm);
				const status = run
					? `<button type="button" data-action="${i}">${ui.go} ➜</button>`
					: `<span class="mg-off">${ui.not_now}</span>`;
				return `<div class="mg-action${run ? "" : " off"}">
					<div class="mg-action-top"><div class="mg-action-icon">${action.icon}</div><h4>${esc(action.title)}</h4>
						${action.tag ? `<span class="mg-chip">${esc(action.tag)}</span>` : ""}</div>
					<p>${rich(action.text)}</p>${status}</div>`;
			})
			.join("");
		return `<div class="mg-label">${ui.make}</div><div class="mg-actions">${cards}</div>`;
	}

	const TAB_COUNT = 4;

	function render(lang, frm, tab) {
		const ui = UI[lang];
		const text = GUIDE[lang];
		const panes = [...sections(lang, frm).map(([, html]) => html), actions_html(lang, frm)];
		const tabs = ui.tabs
			.map((label, i) => `<button type="button" class="mg-tab${i === tab ? " active" : ""}" data-tab="${i}">
				<span class="mg-tab-n">${digits(i + 1, lang)}</span>${esc(label)}</button>`)
			.join("");
		return `<style>${CONTENT_STYLE}${SCREEN_STYLE}</style><div class="mg-dialog mg-guide" lang="${lang}">
			<div class="mg-hero">
				<div class="mg-hero-icon">📄</div>
				<div><h2>${esc(text.title)}</h2><p>${esc(text.tagline)}</p></div>
				<div class="mg-hero-right">
					<div class="mg-lang" role="group">
						<button type="button" data-lang="en" class="${lang === "en" ? "active" : ""}">English</button>
						<button type="button" data-lang="ne" class="${lang === "ne" ? "active" : ""}">नेपाली</button>
					</div>
					<button type="button" class="mg-pdf">⬇ ${ui.pdf}</button>
				</div>
			</div>
			<div class="mg-tabs">${tabs}</div>
			${panes.map((html, i) => `<div class="mg-pane${i === tab ? " active" : ""}" data-pane="${i}">${html}</div>`).join("")}
			<div class="mg-foot"><button type="button" class="mg-continue">${ui.cont} ➜</button></div>
		</div>`;
	}

	// The whole guide as one printable page (no tabs, no buttons), for wkhtmltopdf.
	// fonts: {file: data URL} of FONTS; a missing one falls back to the server's fonts.
	function pdf_html(lang, images, fonts) {
		const ui = UI[lang];
		const text = GUIDE[lang];
		const font_faces = FONTS.filter((f) => fonts && fonts[f.file])
			.map((f) => `@font-face { font-family: "GuideDeva"; font-weight: ${f.weight}; font-style: normal;
				src: url("${fonts[f.file]}"); }`)
			.join("\n");
		const body = sections(lang, null, images)
			.map(([heading, html], i) => `<div class="pdf-part${i ? " pdf-break" : ""}">
				<h2 class="pdf-h">${digits(i + 1, lang)}. ${esc(heading)}</h2>${html}</div>`)
			.join("");
		return `<!DOCTYPE html><html><head><meta charset="utf-8"><style>${font_faces}${CONTENT_STYLE}
			body, .mg-guide { margin: 0; font-family: "GuideDeva", "Noto Sans", "Noto Sans Devanagari", "Lohit Devanagari", Arial, sans-serif; }
			.pdf-top { background: #166534; color: #fff; padding: 14px 18px; border-radius: 10px; margin-bottom: 16px; }
			.pdf-top h1 { margin: 0; font-size: 22px; color: #fff; } .pdf-top p { margin: 3px 0 0; font-size: 13px; color: #dcfce7; }
			.pdf-h { font-size: 18px; color: #166534; border-bottom: 2px solid #bbf7d0; padding-bottom: 4px; margin: 0 0 14px; }
			.pdf-break { page-break-before: always; }
			.mg-cards, .mg-step, .mk-box { page-break-inside: avoid; }
		</style></head><body><div class="mg-guide" lang="${lang}">
			<div class="pdf-top"><h1>${esc(ui.pdf_title)}</h1><p>${esc(text.tagline)}</p></div>
			${body}</div></body></html>`;
	}

	// The screenshots and fonts go into the PDF as data URLs, so wkhtmltopdf never
	// has to fetch them back from the site (which fails when the server can't
	// reach its own host name). One that fails to load is simply left out.
	function read_as_data_url(url) {
		return fetch(url)
			.then((r) => (r.ok ? r.blob() : null))
			.then((blob) => blob && new Promise((resolve) => {
				const reader = new FileReader();
				reader.onload = () => resolve(reader.result);
				reader.onerror = () => resolve(null);
				reader.readAsDataURL(blob);
			}))
			.catch(() => null);
	}

	function download_pdf(lang) {
		const files = Object.values(SHOTS).flatMap((shot) => shot.files);
		return Promise.all([
			Promise.all(files.map((file) => read_as_data_url(SHOT_DIR + file))),
			Promise.all(FONTS.map((f) => read_as_data_url(FONT_DIR + f.file))),
		]).then(([image_urls, font_urls]) => {
			const images = {};
			files.forEach((file, i) => image_urls[i] && (images[file] = image_urls[i]));
			const fonts = {};
			FONTS.forEach((f, i) => font_urls[i] && (fonts[f.file] = font_urls[i]));
			frappe.render_pdf(pdf_html(lang, images, fonts), {
				orientation: "Portrait",
				report_name: lang === "ne" ? "Memo_Log_Guide_Nepali.pdf" : "Memo_Log_Guide_English.pdf",
			});
		});
	}

	function open(frm) {
		const dialog = new frappe.ui.Dialog({
			title: "📘 Guide · मार्गदर्शन",
			size: "extra-large",
			fields: [{ fieldtype: "HTML", fieldname: "guide" }],
		});
		const $body = dialog.fields_dict.guide.$wrapper;
		let lang = "en"; // always opens in English
		let tab = 0;

		const show_tab = (i) => {
			tab = i;
			$body.find(".mg-tab").removeClass("active").filter(`[data-tab="${i}"]`).addClass("active");
			$body.find(".mg-pane").removeClass("active").filter(`[data-pane="${i}"]`).addClass("active");
			$body.find(".mg-continue").toggle(i < TAB_COUNT - 1);
		};
		const draw = () => {
			$body.html(render(lang, frm, tab));
			show_tab(tab);
			$body.find(".mg-lang button").on("click", function () {
				lang = $(this).attr("data-lang");
				draw();
			});
			$body.find(".mg-pdf").on("click", function () {
				const $btn = $(this).prop("disabled", true);
				download_pdf(lang);
				setTimeout(() => $btn.prop("disabled", false), 3000);
			});
			$body.find(".mg-shot img").on("click", function () {
				window.open($(this).attr("data-full"), "_blank");
			});
			$body.find(".mg-tab").on("click", function () {
				show_tab(parseInt($(this).attr("data-tab")));
			});
			$body.find(".mg-continue").on("click", () => show_tab(Math.min(tab + 1, TAB_COUNT - 1)));
			$body.find(".mg-action button").on("click", function () {
				const action = GUIDE[lang].actions[parseInt($(this).attr("data-action"))];
				const run = ACTIONS[action.run](frm);
				dialog.hide();
				if (run) run();
			});
		};
		draw();
		dialog.show();
		return dialog;
	}

	window.avinashgroup_app.memo_log_guide = {
		open, render, pdf_html, GUIDE, STAGES,
		// shared with memo_template_guide.js (Document Template list), so both guides look the same
		styles: { content: CONTENT_STYLE, screen: SCREEN_STYLE },
		helpers: { esc, rich, digits, field, empty, grid, box, btn },
	};

	frappe.ui.form.on("Memo Log", {
		refresh(frm) {
			frm.add_custom_button(BUTTON_LABEL, () => open(frm));
		},
	});
})();
