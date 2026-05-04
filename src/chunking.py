from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

def get_chunks(content: str, metadata: dict) -> list[dict]:
    """
    מקבל טקסט ומטא-דאטה, ומחזיר רשימה של מקטעים (Chunks) חכמים.
    """

    headers_to_split_on = [
        ("#", "Header 1"),
        ("##", "Header 2"),
        ("###", "Header 3"),
    ]

    markdown_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=headers_to_split_on,
        strip_headers=False
    )

    page_title = metadata.get('page_title', '')
    full_text = f"Page: {page_title}\n\n{content}"

    md_header_splits = markdown_splitter.split_text(full_text)

    recursive_splitter = RecursiveCharacterTextSplitter(
        chunk_size=800,
        chunk_overlap=80,
        separators=["\n\n", "\n", ".", " ", ""]
    )

    final_chunks = recursive_splitter.split_documents(md_header_splits)

    processed_chunks = []
    for chunk in final_chunks:
        combined_metadata = {**metadata, **chunk.metadata}
        processed_chunks.append({
            "text": chunk.page_content,
            "metadata": combined_metadata
        })

    return processed_chunks
