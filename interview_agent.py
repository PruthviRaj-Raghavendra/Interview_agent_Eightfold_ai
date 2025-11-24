import os
import random
import time
import asyncio
from dotenv import load_dotenv
import gradio as gr
import google.generativeai as genai
import speech_recognition as sr
import edge_tts

load_dotenv()
GEMINI_KEY = os.getenv("GEMINI_API_KEY")
genai.configure(api_key=GEMINI_KEY)
MODEL_NAME = "gemini-2.5-flash"

QUESTION_BANK = {
    "Software Engineer": [
        "Tell me about a challenging bug you fixed.",
        "How do you ensure code quality in team projects?",
        "Describe a design decision you made and why."
    ],
    "Sales": [
        "How would you convince a hesitant customer?",
        "Tell me about a successful pitch you made."
    ],
    "Retail Associate": [
        "How do you handle upset customers politely?",
        "Describe a busy shift you managed well."
    ]
}

SYSTEM_PROMPT = "You are an expert job interviewer. Ask short, relevant questions."

def new_session_state(): return {"role": None, "history": []}
def select_initial_question(role): return random.choice(QUESTION_BANK.get(role, ["Tell me about yourself."]))

async def text_to_speech_edge(text):
    if not text: return None
    output_file = f"response_{random.randint(1000,9999)}.mp3"
    try:
        communicate = edge_tts.Communicate(text, "en-US-AriaNeural")
        await communicate.save(output_file)
        return output_file
    except: return None

def speech_to_text(audio_path):
    r = sr.Recognizer()
    try:
        with sr.AudioFile(audio_path) as source: return r.recognize_google(r.record(source))
    except: return ""

def call_gemini(history, user_msg, role):
    convo = SYSTEM_PROMPT + f"\nRole: {role}\n\n"
    for item in history:
        convo += f"Interviewer: {item['q']}\n"
        if item["a"]: convo += f"Candidate: {item['a']}\n"
    convo += f"Candidate: {user_msg}\nInterviewer:"
    return genai.GenerativeModel(MODEL_NAME).generate_content(convo).text.strip()

async def start_interview(role):
    yield ([], new_session_state(), None, "⚙️ Setting up...", 
           gr.update(visible=True), gr.update(visible=False), None)
    
    state = new_session_state()
    state["role"] = role
    q = select_initial_question(role)
    state["history"].append({"q": q, "a": ""})
    
    yield ([(None, q)], state, None, "🔊 Generating...", 
           gr.update(visible=True), gr.update(visible=False), None)
    
    audio_path = await text_to_speech_edge(q)
    
    yield ([(None, q)], state, audio_path, "🟢 Interview Active", 
           gr.update(visible=True), gr.update(visible=False), None)

async def process_response(state, text_input, audio_input):
    if not state or not state["history"]: return

    yield (
        gr.update(), state, None, "🎧 Processing...", 
        gr.update(), gr.update(), None, 
        "", None
    )

    user_answer = ""
    if audio_input: 
        user_answer = speech_to_text(audio_input)
    elif text_input: 
        user_answer = text_input
    
    if not user_answer: return

    chat_display = []
    if len(state["history"]) > 0: chat_display.append((None, state["history"][0]["q"]))
    for i in range(len(state["history"]) - 1):
        chat_display.append((state["history"][i]["a"], state["history"][i+1]["q"]))
    
    chat_with_user = chat_display + [(user_answer, None)]
    
    yield (
        chat_with_user, state, None, "🧠 Thinking...", 
        gr.update(), gr.update(), None, 
        "", None
    )

    state["history"][-1]["a"] = user_answer
    next_q = call_gemini(state["history"], user_answer, state["role"])
    state["history"].append({"q": next_q, "a": ""})

    audio_response_path = await text_to_speech_edge(next_q)
    
    final_chat = chat_display + [(user_answer, next_q)]
    
    yield (
        final_chat, state, audio_response_path, "🟢 Interview Active", 
        gr.update(), gr.update(), None, 
        "", None
    )


def end_interview(state):
    if not state or not state["history"]:
        return gr.update(), gr.update(), "## No Data", None

    confetti_script = f"""
    <script>
        import('https://cdn.jsdelivr.net/npm/canvas-confetti@1.9.2/dist/confetti.browser.min.js')
        .then(() => {{
            var duration = 3 * 1000;
            var end = Date.now() + duration;
            (function frame() {{
                confetti({{ particleCount: 5, angle: 60, spread: 55, origin: {{ x: 0 }} }});
                confetti({{ particleCount: 5, angle: 120, spread: 55, origin: {{ x: 1 }} }});
                if (Date.now() < end) {{ requestAnimationFrame(frame); }}
            }}());
        }});
    </script>
    <div style="display:none">{time.time()}</div> 
    """

    yield (
        gr.update(visible=False),
        gr.update(visible=True),
        "## 🥁 Calculating Score...\n\nAnalyzing your confidence, clarity, and technical accuracy...", 
        confetti_script
    )

    role = state["role"]
    convo = SYSTEM_PROMPT + f"\nRole: {role}\nHistory:\n"
    for pair in state["history"]: convo += f"Q: {pair['q']}\nA: {pair['a']}\n"
    convo += "\nAnalyze the candidate. Output strictly in Markdown.\n"
    convo += "1. Give a score out of 10.\n2. List 3 Strengths.\n3. List 3 Areas of Improvement."

    feedback = genai.GenerativeModel(MODEL_NAME).generate_content(convo).text.strip()

    yield (
        gr.update(visible=False),
        gr.update(visible=True),
        feedback,
        None
    )

custom_css = """
.gradio-container { padding: 0 !important; max-width: 100% !important; background: #0b0f19; }
#sidebar-col { background-color: #111827; padding: 20px; border-right: 1px solid #374151; min-height: 100vh; }
#main-col { padding: 20px; background-color: #0b0f19; }

#report-card {
    background: #1f2937;
    border: 1px solid #3b82f6;
    border-radius: 15px;
    padding: 40px;
    margin: 20px auto;
    max-width: 800px;
    box-shadow: 0 0 50px rgba(59, 130, 246, 0.2);
    animation: popIn 0.6s cubic-bezier(0.175, 0.885, 0.32, 1.275);
}
@keyframes popIn {
    0% { transform: scale(0.5); opacity: 0; }
    100% { transform: scale(1); opacity: 1; }
}
#report-card .prose {
    text-align: left !important;
    color: #e2e8f0 !important;
    font-size: 1.1rem;
    line-height: 1.6;
}
#report-card h1, #report-card h2 {
    text-align: center !important;
    color: #60a5fa !important;
}

audio { width: 100%; height: 40px; }
.status-badge { background: #1f2937; border: 1px solid #3b82f6; color: #60a5fa; padding: 5px; border-radius: 5px; text-align: center; }
"""

theme = gr.themes.Base(primary_hue="indigo", neutral_hue="slate").set(
    body_background_fill="#0b0f19", block_background_fill="#1f2937",
    button_primary_background_fill="#6366f1", button_primary_text_color="white"
)

with gr.Blocks(theme=theme, css=custom_css, title="AI Interview Pro") as demo:
    
    confetti_box = gr.HTML(visible=False)

    with gr.Row(elem_id="main-row", variant="panel", equal_height=True):
        
        with gr.Column(scale=1, elem_id="sidebar-col", min_width=300):
            gr.Markdown("## 🎙️ AI Interview Pro")
            status_box = gr.Textbox(label="Status", value="Ready", interactive=False, elem_classes="status-badge", show_label=False)
            gr.Markdown("### ⚙️ Settings")
            role_dd = gr.Dropdown(list(QUESTION_BANK.keys()), label="Target Role", value="Software Engineer")
            start_btn = gr.Button("▶️ Start Interview", variant="primary")
            gr.Markdown("---")
            feedback_btn = gr.Button("🏁 End & Get Feedback")
            
        with gr.Column(scale=3, elem_id="main-col"):
            
            with gr.Group(visible=True) as chat_group:
                chat = gr.Chatbot(label="Transcript", height=500, show_copy_button=True, render_markdown=True)
                ai_audio_out = gr.Audio(label="Voice", autoplay=True, interactive=False, show_label=False, show_download_button=False)
                with gr.Group():
                    with gr.Row():
                        user_audio_in = gr.Audio(
                            sources=["microphone"], 
                            type="filepath", 
                            show_label=False, 
                            container=True, 
                            interactive=True
                        )
                        txt_in = gr.Textbox(show_label=False, placeholder="Answer here...", scale=2, container=True)
                        send_btn = gr.Button("Send", scale=0, variant="primary")

            with gr.Group(visible=False, elem_id="report-card") as feedback_group:
                gr.Markdown("# 🏆 Interview Complete!")
                feedback_display = gr.Markdown("Waiting for results...", elem_classes="feedback-content")
                restart_btn = gr.Button("🔄 Start New Interview", variant="primary")

    state_store = gr.State(new_session_state())

    start_btn.click(start_interview, inputs=[role_dd], outputs=[chat, state_store, ai_audio_out, status_box, chat_group, feedback_group, confetti_box])
    
    send_btn.click(process_response, 
                   [state_store, txt_in, user_audio_in], 
                   [chat, state_store, ai_audio_out, status_box, chat_group, feedback_group, confetti_box, txt_in, user_audio_in])
    
    txt_in.submit(process_response, 
                  [state_store, txt_in, user_audio_in], 
                  [chat, state_store, ai_audio_out, status_box, chat_group, feedback_group, confetti_box, txt_in, user_audio_in])
    
    feedback_btn.click(end_interview, inputs=[state_store], outputs=[chat_group, feedback_group, feedback_display, confetti_box])
    restart_btn.click(start_interview, inputs=[role_dd], outputs=[chat, state_store, ai_audio_out, status_box, chat_group, feedback_group, confetti_box])

demo.launch()
