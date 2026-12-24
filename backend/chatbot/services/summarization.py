from chatbot.services.gemini import generate_answer
from chatbot.services.rag import split_text


def summarize_text(text):
    passages = split_text(text, chunk_size=15000, overlap=300)
    if not passages:
        return "No readable text was extracted from this file."

    section_summaries = []
    for offset in range(0, len(passages), 4):
        context = "\n\n".join(
            f"[Section {offset + index + 1}]\n{passage}"
            for index, passage in enumerate(passages[offset : offset + 4])
        )
        section_summaries.append(
            generate_answer(
                [],
                (
                    "Summarize the provided document sections. Preserve important "
                    "facts, names, dates, figures, and uncertainty. Do not invent details."
                ),
                context=context,
            )
        )

    return generate_answer(
        [],
        (
            "Combine these section summaries into a concise, accurate document summary "
            "with key points. Preserve disagreements and uncertainty."
        ),
        context="\n\n".join(section_summaries),
    )
