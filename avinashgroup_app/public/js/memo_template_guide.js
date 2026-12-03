// "Guide" on the Document Template list: how to make your own memo template by
// duplicating the "Memo" template and changing its heading, To, From, CC, table
// and text. English by default, with a Nepali switch.
//
// Four tabs:
//   1. Why duplicate?   - what a memo template is and why you copy "Memo";
//   2. Make a template  - numbered steps, each with a drawing of the form;
//   3. Fields to fill   - every memo field: what to write, with an example;
//   4. What next        - buttons: duplicate "Memo" now, open it, Memo Generator.
//
// "Memo" is a fixture (hooks.py): a migrate puts it back as it is in the app, so
// changes made to "Memo" itself are lost. That is why the guide says to copy it.
//
// Loaded as doctype_list_js on Document Template (hooks.py), after
// memo_log_guide.js, whose styles and drawing helpers it uses.
(() => {
	window.avinashgroup_app = window.avinashgroup_app || {};
	if (window.avinashgroup_app.memo_template_guide) return; // already loaded

	const BUTTON_LABEL = "📘 Guide / मार्गदर्शन";
	const MASTER = "Memo"; // the template everyone copies
	const TAB_COUNT = 4;

	const shared = () => window.avinashgroup_app.memo_log_guide;

	const UI = {
		en: {
			tabs: ["Why duplicate?", "Make a template", "Fields to fill", "What next"],
			title: "Memo Template",
			tagline: "Make your own memo template by copying “Memo”",
			steps: "Do this, step by step",
			tips: "Good to know",
			avoid: "Don't do this",
			on_form: "On the form",
			col_field: "Field",
			col_write: "What to write",
			col_example: "Example",
			make: "What you can do from here",
			go: "Open",
			cont: "Continue",
			flow: "How it works",
		},
		ne: {
			tabs: ["किन डुप्लिकेट?", "टेम्प्लेट बनाउने", "के भर्ने", "अब के?"],
			title: "मेमो टेम्प्लेट",
			tagline: "“Memo” कपी गरेर आफ्नै मेमो टेम्प्लेट बनाउनुहोस्",
			steps: "यसरी गर्नुहोस्",
			tips: "थाहा पाउनुहोस्",
			avoid: "यस्तो नगर्नुहोस्",
			on_form: "फारममा",
			col_field: "फिल्ड",
			col_write: "के लेख्ने",
			col_example: "उदाहरण",
			make: "यहाँबाट के गर्न सकिन्छ",
			go: "खोल्नुहोस्",
			cont: "अगाडि",
			flow: "कसरी हुन्छ",
		},
	};

	// Drawings of the Document Template form (labels in English, as on the form).
	const MOCKS = {
		duplicate: () => {
			const { box, btn, esc } = shared().helpers;
			return box("", `<table class="mk-bar"><tr>
				<td><b class="mk-h">${esc(MASTER)}</b></td>
				<td class="mk-right">${btn("Preview", "blue")} ${btn("⋯", "hi")} ${btn("Save", "dark")}</td></tr></table>
				<table class="mk-bar"><tr><td></td><td class="mk-right"><div class="mk-menu">
					<div class="mk-menu-item">Print</div>
					<div class="mk-menu-item hi">Duplicate  (Shift+D)</div>
					<div class="mk-menu-item">Copy to Clipboard</div></div></td></tr></table>`);
		},
		name: () => {
			const { box, grid, field } = shared().helpers;
			return box("", grid([
				[field("Template Name", "Uniform Purchase Memo", "req"), field("Letter Head", "")],
				[field("Companies", ""), `<td class="mk-cell"><div class="mk-lbl">&nbsp;</div>
					<div>☑ <b>Is Active</b> &nbsp;&nbsp; ☑ <b>Is Memo</b></div></td>`],
			]));
		},
		memo: () => {
			const { box, grid, field } = shared().helpers;
			return box("Memo Template", grid([
				[field("Memo Heading", "Internal Memo", "hi"), field("Table Rows", "3", "hi")],
				[field("To", "Chief Executive Officer", "hi"), field("Table Columns", "4", "hi")],
				[field("From", "Admin Department", "hi"), `<td class="mk-cell" rowspan="3"><div class="mk-lbl">Table Headings</div>
					<div class="mk-area mk-hi" style="margin:0;white-space:pre-line">SN\nParticular\nQty\nAmount</div></td>`],
				[field("CC", "Accounts Department", "hi")],
				[field("Subject", "Approval for the purchase of …", "hi")],
			]));
		},
		text: () => {
			const { box } = shared().helpers;
			return box("Memo Text", `<div class="mk-lbl">Text Above Table</div>
				<div class="mk-area">Dear Sir,<br>This memo is prepared to take approval for …<br>The details are as follows:</div>
				<div class="mk-lbl">Text Below Table</div>
				<div class="mk-area">Kindly request for your approval.</div>`);
		},
		use: () => {
			const { box, grid, field } = shared().helpers;
			return box("Memo Log", grid([[field("Memo Template", "Uniform Purchase Memo", "hi"), field("Date", "2026-12-02")]]));
		},
	};

	// **text** renders bold - the buttons and fields to look for on the screen.
	const GUIDE = {
		en: {
			about:
				"A **memo template** is a ready memo: its heading, To, From, CC, subject, table and text are filled in already. When someone picks it on a **Memo Log**, all of that comes in by itself, so they only change what is different. The easiest way to make a new one is to **duplicate the “Memo” template** and change it.",
			why: [
				["Copy", "Duplicate **Memo** — everything is already set up"],
				["Change", "Give it a new name; change heading, To, From, CC, table and text"],
				["Save", "Keep **Is Memo** and **Is Active** ticked, then **Save**"],
				["Use", "Pick it in **Memo Log ▸ Memo Template**"],
			],
			steps: [
				["Open “Memo” and duplicate it", "Open the **Memo** template in this list, then **⋯ ▸ Duplicate** (or press **Shift+D**). Quicker: press **Duplicate “Memo” now** on the last tab of this guide.", "duplicate"],
				["Give it a new name", "Type a new **Template Name**, for example “Uniform Purchase Memo”. The name must be new — two templates can't have the same name. Keep **Is Memo** and **Is Active** ticked.", "name"],
				["Change the memo details", "Change **Memo Heading**, **To**, **From**, **CC** and **Subject** to what this kind of memo needs. Set the table: **Table Rows** (with the heading row), **Table Columns**, and **Table Headings**, one per line.", "memo"],
				["Change the text", "Write the fixed words in **Text Above Table** and **Text Below Table** — the greeting, the request, the closing line.", "text"],
				["Save and check", "Press **Save**, then **Preview** to see the memo paper as it will print. Change and save again until it looks right."],
				["Use it", "On a new **Memo Log**, pick your template in **Memo Template** — the heading, text and table fill themselves. It is also in the **Memo Generator**.", "use"],
			],
			tips: [
				"The template only fills the memo — on each Memo Log the values can still be changed.",
				"**Companies**, **Letter Head** and the other sections are not used for memos. Leave them as they are.",
				"Make one template for each kind of memo you write often (purchase, leave, repair…).",
			],
			avoid: [
				"Don't change the **Memo** template itself — a system update puts it back, and your changes are lost. Always duplicate it.",
				"Don't untick **Is Memo** — then the template disappears from Memo Log.",
				"Don't untick **Is Active** on a template people still use — it can't be picked any more.",
			],
			fields: [
				["Template Name", "A new, clear name for this kind of memo", "Uniform Purchase Memo"],
				["Memo Heading", "The heading on top of the paper", "Internal Memo"],
				["To", "Who the memo is for", "Chief Executive Officer"],
				["From", "Who sends it", "Admin Department"],
				["CC", "Who gets a copy", "Accounts Department"],
				["Subject", "One line: what the memo is about", "Approval for the purchase of staff uniform"],
				["Table Rows", "Rows in the table, with the heading row. 0 = no table", "3"],
				["Table Columns", "Columns in the table", "4"],
				["Table Headings", "One column heading per line", "SN / Particular / Qty / Amount"],
				["Text Above Table", "The words before the table", "Dear Sir, … The details are as follows:"],
				["Text Below Table", "The words after the table", "Kindly request for your approval."],
				["Is Memo / Is Active", "Keep both ticked", "☑ ☑"],
			],
			actions: [
				{ icon: "📄", run: "duplicate", tag: "Easiest", title: "Duplicate “Memo” now", text: "Opens a copy of **Memo** with the name empty — type a new name, change the fields, **Save**." },
				{ icon: "🔎", run: "open_master", title: "Open “Memo”", text: "See the master template. Look, but duplicate it before changing." },
				{ icon: "🧩", run: "generator", title: "Memo Generator", text: "Try your template with a live preview." },
				{ icon: "🗂️", run: "memo_log", title: "Memo Log list", text: "Make a memo with your template." },
			],
		},
		ne: {
			about:
				"**मेमो टेम्प्लेट** भनेको तयारी मेमो हो: हेडिङ, To, From, CC, विषय, टेबल र लेख पहिल्यै भरिएका हुन्छन्। **Memo Log** मा यसलाई छानेपछि ती सबै आफैँ आउँछन्, अनि फरक भएको मात्र बदले पुग्छ। नयाँ बनाउने सबैभन्दा सजिलो तरिका: **“Memo” टेम्प्लेट डुप्लिकेट** गरेर बदल्नुहोस्।",
			why: [
				["कपी", "**Memo** डुप्लिकेट गर्नुहोस् — सबै पहिल्यै मिलाइएको छ"],
				["बदल्ने", "नयाँ नाम दिनुहोस्; हेडिङ, To, From, CC, टेबल र लेख बदल्नुहोस्"],
				["सेभ", "**Is Memo** र **Is Active** टिक राखेर **Save** गर्नुहोस्"],
				["प्रयोग", "**Memo Log ▸ Memo Template** मा छान्नुहोस्"],
			],
			steps: [
				["“Memo” खोलेर डुप्लिकेट गर्नुहोस्", "यो लिस्टमा **Memo** टेम्प्लेट खोल्नुहोस्, अनि **⋯ ▸ Duplicate** (वा **Shift+D**)। अझ छिटो: यो गाइडको अन्तिम ट्याबमा **“Memo” अहिले डुप्लिकेट गर्नुहोस्** थिच्नुहोस्।", "duplicate"],
				["नयाँ नाम दिनुहोस्", "नयाँ **Template Name** लेख्नुहोस्, जस्तै “Uniform Purchase Memo”। नाम नयाँ हुनुपर्छ — दुई टेम्प्लेटको एउटै नाम हुँदैन। **Is Memo** र **Is Active** टिक नै राख्नुहोस्।", "name"],
				["मेमोको विवरण बदल्नुहोस्", "यस्तो मेमोलाई चाहिनेअनुसार **Memo Heading**, **To**, **From**, **CC** र **Subject** बदल्नुहोस्। टेबल मिलाउनुहोस्: **Table Rows** (हेडिङ रो सहित), **Table Columns**, र **Table Headings** एक लाइनमा एउटा।", "memo"],
				["लेख बदल्नुहोस्", "**Text Above Table** र **Text Below Table** मा सधैँ आउने शब्द लेख्नुहोस् — सम्बोधन, अनुरोध, अन्तिम लाइन।", "text"],
				["सेभ गरेर जाँच्नुहोस्", "**Save** थिचेर **Preview** थिच्नुहोस्, प्रिन्टमा जस्तै मेमो देखिन्छ। ठीक नभएसम्म बदलेर फेरि सेभ गर्नुहोस्।"],
				["प्रयोग गर्नुहोस्", "नयाँ **Memo Log** मा **Memo Template** मा आफ्नो टेम्प्लेट छान्नुहोस् — हेडिङ, लेख र टेबल आफैँ भरिन्छ। **Memo Generator** मा पनि छ।", "use"],
			],
			tips: [
				"टेम्प्लेटले मेमो भरिदिन्छ मात्र — हरेक Memo Log मा मान अझै बदल्न मिल्छ।",
				"**Companies**, **Letter Head** र अरू सेक्सन मेमोमा प्रयोग हुँदैनन्। जस्ताको तस्तै छोड्नुहोस्।",
				"धेरै लेखिने हरेक किसिमको मेमोका लागि एउटा टेम्प्लेट बनाउनुहोस् (खरिद, बिदा, मर्मत…)।",
			],
			avoid: [
				"**Memo** टेम्प्लेट आफैँ नबदल्नुहोस् — सिस्टम अपडेटले फेरि पहिलेकै बनाउँछ र तपाईंको परिवर्तन हराउँछ। सधैँ डुप्लिकेट गर्नुहोस्।",
				"**Is Memo** को टिक नहटाउनुहोस् — नत्र टेम्प्लेट Memo Log बाट हराउँछ।",
				"अझै प्रयोग भइरहेको टेम्प्लेटको **Is Active** टिक नहटाउनुहोस् — फेरि छान्न मिल्दैन।",
			],
			fields: [
				["Template Name", "यो किसिमको मेमोको नयाँ, बुझिने नाम", "Uniform Purchase Memo"],
				["Memo Heading", "पेपरको माथिको हेडिङ", "Internal Memo"],
				["To", "मेमो कसलाई", "Chief Executive Officer"],
				["From", "कसले पठाउने", "Admin Department"],
				["CC", "कसलाई कपी", "Accounts Department"],
				["Subject", "एक लाइन: मेमो केबारे", "Approval for the purchase of staff uniform"],
				["Table Rows", "टेबलका रो, हेडिङ रो सहित। ० = टेबल छैन", "३"],
				["Table Columns", "टेबलका कोलम", "४"],
				["Table Headings", "एक लाइनमा एउटा कोलम हेडिङ", "SN / Particular / Qty / Amount"],
				["Text Above Table", "टेबलअघिका शब्द", "Dear Sir, … The details are as follows:"],
				["Text Below Table", "टेबलपछिका शब्द", "Kindly request for your approval."],
				["Is Memo / Is Active", "दुवै टिक राख्नुहोस्", "☑ ☑"],
			],
			actions: [
				{ icon: "📄", run: "duplicate", tag: "सजिलो", title: "“Memo” अहिले डुप्लिकेट गर्नुहोस्", text: "नाम खाली राखेर **Memo** को कपी खुल्छ — नयाँ नाम लेख्नुहोस्, फिल्ड बदल्नुहोस्, **Save** गर्नुहोस्।" },
				{ icon: "🔎", run: "open_master", title: "“Memo” खोल्नुहोस्", text: "मूल टेम्प्लेट हेर्नुहोस्। हेर्न मात्र — बदल्नुअघि डुप्लिकेट गर्नुहोस्।" },
				{ icon: "🧩", run: "generator", title: "Memo Generator", text: "लाइभ प्रिभ्यूसहित आफ्नो टेम्प्लेट चलाएर हेर्नुहोस्।" },
				{ icon: "🗂️", run: "memo_log", title: "Memo Log लिस्ट", text: "आफ्नो टेम्प्लेटबाट मेमो बनाउनुहोस्।" },
			],
		},
	};

	// Open a copy of "Memo" as a new, unsaved template with an empty name, so
	// the user has to give it its own name before it can be saved.
	function duplicate_master() {
		frappe.db.exists("Document Template", MASTER).then((exists) => {
			if (!exists) {
				frappe.msgprint(__("The “{0}” template is not on this site.", [MASTER]));
				return;
			}
			frappe.model.with_doc("Document Template", MASTER, () => {
				const copy = frappe.model.copy_doc(frappe.get_doc("Document Template", MASTER));
				copy.template_name = "";
				copy.is_memo = 1;
				copy.is_active = 1;
				frappe.set_route("Form", "Document Template", copy.name);
			});
		});
	}

	const ACTIONS = {
		duplicate: duplicate_master,
		open_master: () => frappe.set_route("Form", "Document Template", MASTER),
		generator: () => frappe.set_route("memo-generator"),
		memo_log: () => frappe.set_route("List", "Memo Log"),
	};

	function render(lang, tab) {
		const { esc, rich, digits } = shared().helpers;
		const { content, screen } = shared().styles;
		const ui = UI[lang];
		const text = GUIDE[lang];
		const list = (items) => `<ul>${items.map((item) => `<li>${rich(item)}</li>`).join("")}</ul>`;
		const ref = (mock) => (mock ? `<div class="mg-ref"><div class="mg-ref-lbl">${ui.on_form}</div>${MOCKS[mock]()}</div>` : "");

		// 1 - why duplicate
		const why_cells = text.why
			.map(([t, body]) => `<td><div class="mg-made-t">${esc(t)}</div>${rich(body)}</td>`)
			.join('<td class="arrow">→</td>');
		const pane_why = `<p class="mg-about">${rich(text.about)}</p>
			<div class="mg-label">${ui.flow}</div>
			<table class="mg-flow mg-made"><tr>${why_cells}</tr></table>
			<div class="mg-intro">⚠️ ${rich(text.avoid[0])}</div>`;

		// 2 - make a template
		const steps = text.steps
			.map(([title, body, mock], i) => `<div class="mg-step"><table class="mg-step-t"><tr>
				<td class="mg-num-cell"><div class="mg-num">${digits(i + 1, lang)}</div></td>
				<td><div class="mg-step-h">${rich(title)}</div><p class="mg-step-p">${rich(body)}</p>${ref(mock)}</td>
				</tr></table></div>`)
			.join("");
		const pane_steps = `<div class="mg-label">${ui.steps}</div><div class="mg-steps">${steps}</div>
			<table class="mg-cards"><tr>
				<td class="tips"><div class="mg-label">${ui.tips}</div>${list(text.tips)}</td>
				<td class="avoid"><div class="mg-label">${ui.avoid}</div>${list(text.avoid)}</td></tr></table>`;

		// 3 - fields to fill
		const rows = text.fields
			.map(([name, write, example]) => `<tr><td><b>${esc(name)}</b></td><td>${esc(write)}</td><td class="mt-ex">${esc(example)}</td></tr>`)
			.join("");
		const pane_fields = `<table class="mt-fields"><tr><th>${ui.col_field}</th><th>${ui.col_write}</th><th>${ui.col_example}</th></tr>${rows}</table>`;

		// 4 - what next
		const cards = text.actions
			.map((action, i) => `<div class="mg-action">
				<div class="mg-action-top"><div class="mg-action-icon">${action.icon}</div><h4>${esc(action.title)}</h4>
					${action.tag ? `<span class="mg-chip">${esc(action.tag)}</span>` : ""}</div>
				<p>${rich(action.text)}</p><button type="button" data-action="${i}">${ui.go} ➜</button></div>`)
			.join("");
		const pane_next = `<div class="mg-label">${ui.make}</div><div class="mg-actions">${cards}</div>`;

		const panes = [pane_why, pane_steps, pane_fields, pane_next];
		const tabs = ui.tabs
			.map((label, i) => `<button type="button" class="mg-tab${i === tab ? " active" : ""}" data-tab="${i}">
				<span class="mg-tab-n">${digits(i + 1, lang)}</span>${esc(label)}</button>`)
			.join("");
		const own_style = `
			.mt-fields { width: 100%; border-collapse: collapse; }
			.mt-fields th { text-align: left; font-size: 11px; letter-spacing: .06em; text-transform: uppercase; color: #6b7280;
				border-bottom: 2px solid #e5e7eb; padding: 8px 10px; }
			.mt-fields td { border-bottom: 1px solid #f1f5f9; padding: 9px 10px; vertical-align: top; line-height: 1.5; }
			.mt-fields td.mt-ex { color: #166534; }
			.mt-fields tr:nth-child(even) td { background: #f8fafc; }`;

		return `<style>${content}${screen}${own_style}</style><div class="mg-dialog mg-guide" lang="${lang}">
			<div class="mg-hero">
				<div class="mg-hero-icon">🧾</div>
				<div><h2>${esc(ui.title)}</h2><p>${esc(ui.tagline)}</p></div>
				<div class="mg-hero-right"><div class="mg-lang" role="group">
					<button type="button" data-lang="en" class="${lang === "en" ? "active" : ""}">English</button>
					<button type="button" data-lang="ne" class="${lang === "ne" ? "active" : ""}">नेपाली</button>
				</div></div>
			</div>
			<div class="mg-tabs">${tabs}</div>
			${panes.map((html, i) => `<div class="mg-pane${i === tab ? " active" : ""}" data-pane="${i}">${html}</div>`).join("")}
			<div class="mg-foot"><button type="button" class="mg-continue">${ui.cont} ➜</button></div>
		</div>`;
	}

	function open() {
		if (!shared()) {
			frappe.msgprint(__("The guide could not load. Please reload the page."));
			return;
		}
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
			$body.html(render(lang, tab));
			show_tab(tab);
			$body.find(".mg-lang button").on("click", function () {
				lang = $(this).attr("data-lang");
				draw();
			});
			$body.find(".mg-tab").on("click", function () {
				show_tab(parseInt($(this).attr("data-tab")));
			});
			$body.find(".mg-continue").on("click", () => show_tab(Math.min(tab + 1, TAB_COUNT - 1)));
			$body.find(".mg-action button").on("click", function () {
				const action = GUIDE[lang].actions[parseInt($(this).attr("data-action"))];
				dialog.hide();
				ACTIONS[action.run]();
			});
		};
		draw();
		dialog.show();
		return dialog;
	}

	window.avinashgroup_app.memo_template_guide = { open, render, GUIDE };

	// The Guide button on the Document Template list. Kept beside any list
	// settings another script set, not in place of them.
	const settings = (frappe.listview_settings["Document Template"] = frappe.listview_settings["Document Template"] || {});
	const previous_onload = settings.onload;
	settings.onload = function (listview) {
		if (previous_onload) previous_onload.call(this, listview);
		listview.page.add_inner_button(BUTTON_LABEL, () => open());
	};
})();
