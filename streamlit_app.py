
# streamlit_app.py (final)
import os, io, uuid, tempfile
import streamlit as st
import pandas as pd

from ocr_module import (
    extract_text_pdf, extract_text_docx, extract_text_image,
    parse_structured_pdf, smart_fields, summarize_text, clean_money
)

st.set_page_config(page_title="Document Extractor", layout="wide")
st.title("📄 Multi-Document Extractor (Final Version)")

st.sidebar.header("Extraction Settings")
prefer_tables = st.sidebar.checkbox("Prefer PDF Table Extraction", True)
use_ocr_for_pdf = st.sidebar.checkbox("OCR fallback for PDFs", False)
use_llm = st.sidebar.checkbox("Use LLM for summaries", False)

uploads = st.file_uploader("Upload Your Files", type=["pdf","docx","jpg","jpeg","png"], accept_multiple_files=True)

if uploads:
    rows=[]
    raw_dump=[]
    line_items=[]

    for f in uploads:
        raw=f.read()
        ext=f.name.split(".")[-1].lower()

        text=""
        items=[]

        try:
            if ext=="pdf":
                if prefer_tables:
                    text, items = parse_structured_pdf(raw, use_ocr=use_ocr_for_pdf)
                else:
                    text = extract_text_pdf(raw, use_ocr=use_ocr_for_pdf)
            elif ext=="docx":
                text = extract_text_docx(raw)
            else:
                text = extract_text_image(raw)
        except Exception as e:
            text=f"ERROR extracting {f.name}: {e}"

        fields = smart_fields(text, items=items)
        summary = summarize_text(text, items=items, use_llm=use_llm)

        row={
            "file_name":f.name,
            "type":ext.upper(),
            "date":fields.get("date",""),
            "doc_type":fields.get("doc_type",""),
            "identifier":fields.get("identifier",""),
            "vendor":fields.get("vendor",""),
            "counterparty":fields.get("counterparty",""),
            "amount":clean_money(fields.get("amount","")),
            "grand_total":clean_money(fields.get("grand_total","")),
            "tax_total":clean_money(fields.get("tax_total","")),
            "summary":summary
        }
        rows.append(row)
        raw_dump.append({"file_name":f.name,"raw_text":text})

        # add line items
        for it in items:
            new_i = {"file_name":f.name}
            new_i.update(it)
            line_items.append(new_i)

    df = pd.DataFrame(rows)
    st.subheader("Extracted Fields")
    edited = st.data_editor(df, use_container_width=True)

    st.subheader("Line Items")
    if line_items:
        st.dataframe(pd.DataFrame(line_items), use_container_width=True)
    else:
        st.caption("No line items detected.")

    # Excel export
    with tempfile.TemporaryDirectory() as td:
        xlsx=os.path.join(td, f"extracted_{uuid.uuid4().hex}.xlsx")
        with pd.ExcelWriter(xlsx, engine="xlsxwriter") as w:
            edited.to_excel(w, index=False, sheet_name="extracted_fields")
            pd.DataFrame(raw_dump).to_excel(w, index=False, sheet_name="raw_text")
            if line_items:
                pd.DataFrame(line_items).to_excel(w, index=False, sheet_name="line_items")
        st.download_button("📥 Download Excel", open(xlsx,"rb").read(), "extracted.xlsx")

else:
    st.info("Upload PDF/DOCX/JPG/PNG files to extract structured data.")
