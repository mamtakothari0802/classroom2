
# ocr_module.py (final improved)
import io, re, os
from typing import List, Tuple, Dict

def clean_money(val: str) -> str:
    if not val: return ""
    m=re.search(r"(?:₹|INR|Rs\.?)?\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.\d{2})?)", str(val))
    return m.group(1) if m else val

def upscale(img):
    from PIL import Image
    w,h=img.size
    if max(w,h)<1200:
        return img.resize((w*2,h*2), Image.LANCZOS)
    return img

def extract_text_image(raw):
    from PIL import Image
    import pytesseract
    img=Image.open(io.BytesIO(raw))
    img=upscale(img)
    return pytesseract.image_to_string(img, config="--oem 3 --psm 6")

def extract_text_docx(raw):
    import docx
    bio=io.BytesIO(raw)
    doc=docx.Document(bio)
    parts=[p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join([c.text for c in row.cells]))
    return "\n".join(parts)

def extract_text_pdf(raw, use_ocr=False):
    import pdfplumber, pytesseract
    parts=[]
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for p in pdf.pages:
            txt=p.extract_text() or ""
            if use_ocr and len(txt.strip())<20:
                img=p.to_image(resolution=300).original
                img=upscale(img)
                txt=pytesseract.image_to_string(img, config="--oem 3 --psm 6")
            parts.append(txt)
    return "\n".join(parts)

def parse_structured_pdf(raw, use_ocr=False):
    import pdfplumber, pytesseract
    full=[]
    items=[]
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for p in pdf.pages:
            full.append(p.extract_text() or "")
            try:
                tables=p.extract_tables()
                if not tables: continue
                for tb in tables:
                    header=[c.lower() if c else "" for c in tb[0]]
                    if any("qty" in h or "quantity" in h for h in header):
                        for row in tb[1:]:
                            rec={"description":"","qty":"","rate":"","amount":""}
                            for i,v in enumerate(row):
                                col=header[i] if i<len(header) else f"col{i}"
                                v=(v or "").strip()
                                if "desc" in col or "item" in col: rec["description"]=v
                                if "qty" in col: rec["qty"]=v
                                if "rate" in col or "price" in col: rec["rate"]=v
                                if "amount" in col or "total" in col: rec["amount"]=v
                            items.append(rec)
            except: pass
    return ("\n".join(full), items)

def smart_fields(text, items=None):
    f={"doc_type":"","identifier":"","amount":"","grand_total":"","tax_total":"","vendor":"","counterparty":"","date":""}
    t=text or ""

    # doc detection
    if "invoice" in t.lower(): f["doc_type"]="invoice"
    elif "purchase order" in t.lower() or "po number" in t.lower(): f["doc_type"]="purchase_order"
    elif "statement" in t.lower(): f["doc_type"]="bank_statement"
    elif "minutes" in t.lower(): f["doc_type"]="meeting_minutes"
    elif "receipt" in t.lower() or "bill" in t.lower(): f["doc_type"]="receipt"

    # identifier
    id_pat=[
        r"Invoice\s*No[:\s]*([A-Z0-9\-\/]+)",
        r"PO\s*Number[:\s]*([A-Z0-9\-\/]+)",
        r"Bill\s*No[:\s]*([A-Z0-9\-\/]+)",
    ]
    for p in id_pat:
        m=re.search(p,t,re.I)
        if m: f["identifier"]=m.group(1); break

    # date
    d_pat=[
        r"(\d{1,2}[ -/](Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[ -/]\d{2,4})",
        r"(\d{4}-\d{2}-\d{2})",
        r"(\d{1,2}/\d{1,2}/\d{2,4})"
    ]
    for p in d_pat:
        m=re.search(p,t,re.I)
        if m: f["date"]=m.group(1); break

    # parties
    vm=re.search(r"Vendor[:\s-]*(.+)",t,re.I)
    if vm: f["vendor"]=vm.group(1).strip()
    cm=re.search(r"(Bill To|Ship To|Client)[:\s-]*(.+)",t,re.I)
    if cm: f["counterparty"]=cm.group(2).strip()

    # totals
    gm=re.search(r"(Grand Total|Total Amount)[:\s₹]*([0-9,]+\.\d{2})",t,re.I)
    if gm: f["grand_total"]=gm.group(2)

    tm=re.search(r"(GST|CGST|SGST|IGST)[^\n]*[:₹\s]*([0-9,]+\.\d{2})",t,re.I)
    if tm: f["tax_total"]=tm.group(2)

    if items:
        try:
            vals=[]
            for it in items:
                a=clean_money(it.get("amount",""))
                if a: vals.append(float(a.replace(",","")))
            if vals:
                f["amount"]=f"{sum(vals):,.2f}"
        except:
            pass

    if not f["amount"]:
        f["amount"]=f["grand_total"] or f["tax_total"] or ""

    return f

def summarize_text(text, items=None, use_llm=False):
    if use_llm and os.getenv("OPENAI_API_KEY"):
        try:
            from openai import OpenAI
            client=OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
            item_str=""
            if items:
                item_str="\n".join([f"- {i.get('description','')} x{i.get('qty','')} = {i.get('amount','')}" for i in items])
            prompt=f"Summarize:\n{text[:8000]}\nItems:\n{item_str}"
            r=client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role":"user","content":prompt}]
            )
            return r.choices[0].message.content
        except:
            pass

    # fallback
    lines=[l for l in (text or "").splitlines() if l.strip()]
    return "\n".join(lines[:15])
