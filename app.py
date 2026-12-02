from pathlib import Path

import streamlit as st

import pipeline

SAMPLE_TRANSCRIPT = Path(__file__).parent / "Data" / "Apple Con Call Transcript.docx"

st.set_page_config(
    layout="wide",
    page_title="Conference Calls Transcript Sentiment Analyzer",
    page_icon="📊",
)


# Models are loaded once per server process and only when first needed, so
# the page renders immediately and later interactions don't reload them.
@st.cache_resource(show_spinner="Loading sentiment model...")
def load_sentiment_model():
    return pipeline.load_sentiment_model()


@st.cache_resource(show_spinner="Loading emotion model...")
def load_emotion_model():
    return pipeline.load_emotion_model()


@st.cache_resource(show_spinner="Loading language model...")
def load_ner_model():
    return pipeline.load_ner_model()


def color_sentiment(val):
    if val == "Positive":
        return "background-color: lightgreen; color: black"
    elif val == "Neutral":
        return "background-color: yellow; color: black"
    elif val == "Negative":
        return "background-color: red; color: white"
    return ""


def sync_uploaded_file(uploaded_file):
    """Parse a newly uploaded file once and drop results from the previous one."""
    file_id = uploaded_file.file_id if uploaded_file is not None else None
    if st.session_state.get("file_id") == file_id:
        return

    for key in ("df", "labeled_df", "parse_error"):
        st.session_state.pop(key, None)
    st.session_state.file_id = file_id

    if uploaded_file is not None:
        try:
            st.session_state.df = pipeline.parse_transcript(uploaded_file)
        except pipeline.TranscriptFormatError as exc:
            st.session_state.parse_error = str(exc)


st.sidebar.markdown(
    """
        <style>
            .main-title {
                text-align: center;
                font-size: 1.5em;
                color: #4A90E2;
                font-weight: bold;
            }

            .sub-heading {
                text-align: center;
                font-size: 1.2em;
                color: grey;
            }

            .info-card {
                background-color: #F5F5F5;
                padding: 20px;
                border-radius: 20px;
                box-shadow: 0 4px 8px rgba(0, 0, 0, 0.1);
                margin: 20px 0;
            }

            .feature-list {
                font-size: 1.2em;
                color: #2C3E50;
                line-height: 1.8;
            }

        </style>
    """,
    unsafe_allow_html=True,
)

st.sidebar.markdown(
    '<div class="main-title">Conference Calls Transcript Sentiment Analyzer 📊</div>',
    unsafe_allow_html=True,
)

st.sidebar.markdown(
    '<div class="sub-heading">Gain Valuable Insights from Conference Call Transcripts</div>',
    unsafe_allow_html=True,
)

st.sidebar.markdown(
    """
    <div class="info-card">
        <p class="feature-list">📤 <strong>Upload & Analyze:</strong> Easily upload transcripts and receive <em>instant sentiment analysis</em>.</p>
        <p class="feature-list">📊 <strong>Sentiment Detection:</strong> Identify whether the sentiment is <em>Positive</em>, <em>Negative</em>, or <em>Neutral</em>.</p>
        <p class="feature-list">😀 <strong>Emotion Detection:</strong> Classify the statement into one of the following emotions; <em>Anger</em>, <em>Disgust</em>, <em>Fear</em>, <em>Joy</em>, <em>Neutral</em>, <em>Sadness</em>, or <em>Surprise</em>.</p>
        <p class="feature-list">📈 <strong>Interactive Visualization:</strong> Explore sentiment trends through <em>dynamic charts</em> and <em>graphs</em>.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

uploaded_file = st.sidebar.file_uploader("Upload a Word Document (DOCX)", type=["docx"])

st.sidebar.download_button(
    label="⬇️ Download Sample Transcript",
    data=SAMPLE_TRANSCRIPT.read_bytes(),
    file_name="sample_transcript.docx",
    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
)

sync_uploaded_file(uploaded_file)

st.subheader("Uploaded File Content")

df = st.session_state.get("df")

if "parse_error" in st.session_state:
    st.error(st.session_state.parse_error)
elif df is not None:
    st.dataframe(df)
else:
    st.markdown(
        "<p style='color: grey;'>Please upload a valid Word document (DOCX) to view its content and perform sentiment analysis.</p>",
        unsafe_allow_html=True,
    )

if df is not None and st.button("Analyze"):
    sentiment_classifier = load_sentiment_model()
    emotion_classifier = load_emotion_model()
    nlp = load_ner_model()

    progress_bar = st.progress(0.0, text="Analyzing, please wait...")
    st.session_state.labeled_df = pipeline.analyze(
        df,
        sentiment_classifier,
        emotion_classifier,
        nlp,
        progress=lambda fraction, message: progress_bar.progress(fraction, text=message),
    )
    progress_bar.empty()

labeled_df = st.session_state.get("labeled_df")

if labeled_df is not None:
    st.divider()
    st.subheader("Analyzed Content")
    st.dataframe(labeled_df.style.map(color_sentiment, subset=["Sentiment Label"]))

    st.markdown(
        "<p style='color: grey;'>Download the table above and upload it to Power BI to generate a sentiment analysis report with visualizations.</p>",
        unsafe_allow_html=True,
    )

    st.download_button(
        label="Download CSV",
        data=labeled_df.to_csv(index=False).encode("utf-8"),
        file_name="conference_call_transcripts.csv",
        mime="text/csv",
    )

st.sidebar.markdown(
    "<p style='color: grey; text-align: center;'>made by <a style = 'text-decoration: None;' target='_blank' href= 'https://github.com/razanaqvi14'>Ali Raza</a></p>",
    unsafe_allow_html=True,
)
