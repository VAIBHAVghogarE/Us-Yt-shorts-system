"""
YouTube Shorts Full Automation - 2D Realistic Version
For iQOO Neo 10R (Termux) + Linux Mint PC

Kaam: Script run karte hi
 1. Best trending topic chunega (Psychology + Everyday Mysteries)
 2. Title, Description, Tags, Script banayega
 3. Edge TTS se US male voice banayega
 4. Realistic 2D video banayega - har baar kapde, background, din/raat alag
 5. Script ke hisaab se props dikhayega - jaise mobile word pe mobile
 6. YouTube API se raat 9:30 IST pe schedule kar dega

Run: python shorts_auto.py
Config: config.json me API keys dalo
"""

import os, json, random, math, textwrap, subprocess, datetime, re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import cv2, numpy as np

BASE = Path(__file__).parent
CONFIG_FILE = BASE / "config.json"
OUT_DIR = BASE / "output"
OUT_DIR.mkdir(exist_ok=True)

def load_config():
    if CONFIG_FILE.exists():
        return json.loads(CONFIG_FILE.read_text())
    cfg = {
        "YOUTUBE_API_KEY": "PASTE_YOUR_YOUTUBE_API_KEY",
        "GEMINI_API_KEY": "PASTE_YOUR_GEMINI_API_KEY",
        "YOUTUBE_CLIENT_SECRETS": "client_secrets.json",
        "TARGET_COUNTRY": "US",
        "VOICE": "en-US-ChristopherNeural",
        "SCHEDULE_TIME_IST": "21:30",
        "VIDEO_W": 720,
        "VIDEO_H": 1280,
        "FPS": 24
    }
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2))
    print("config.json ban gaya, usme API keys dalo phir dobara chalao")
    return cfg

CONFIG = load_config()

# MODIFIED RESEARCHER PROMPT - Original me tha No animation, only stock footage.
# Humne modify kiya: Stock hata diya, 2D realistic animation final hai, copyright free, phone pe banta hai.
RESEARCHER_PROMPT = """
You are expert YouTube Shorts topic researcher for faceless channel.
Target: USA, 18-45, American English
Niche: Human Psychology + Everyday Mysteries
Core: Why humans do weird relatable things daily
Format: 35-55 sec, vertical 9:16, faceless, 2D realistic animation (NO stock footage, NO 3D)
Visuals: 2D realistic character + realistic environment (street, home, coffee shop, park)
Editing: Android phone, CapCut free
Budget: Zero
Rules: Relatable to average American, instant curiosity gap in 2 sec, evergreen 2 years,
producible with 2D animation props (phone, fridge, car, bed, etc), fits 45 sec script.
Avoid: 3 Psychology Facts, What is Gaslighting, 5 Ways To Be Happy, History of Brain
"""

FALLBACK_TOPICS = [
    {"title": "Why You Forget Why You Walked Into a Room", "hook": "You walk into a room and instantly forget why you came here.", "prop": "door", "difficulty": "Easy"},
    {"title": "Why You Check the Fridge Twice", "hook": "You just checked the fridge. Nothing changed. You check again.", "prop": "fridge", "difficulty": "Easy"},
    {"title": "Why You Turn Down Radio to Find Address", "hook": "You are lost, and the first thing you do is turn the radio down.", "prop": "car", "difficulty": "Easy"},
    {"title": "Why You Hate Your Voice on Voice Notes", "hook": "You hear yourself on a voice note and you go, do I really sound like THAT?", "prop": "phone", "difficulty": "Easy"},
    {"title": "Why You Can't Stop Checking Your Phone", "hook": "No notification. Still you check your phone.", "prop": "phone", "difficulty": "Easy"},
    {"title": "Why You Remember Embarrassing Moments at 3AM", "hook": "It's 3AM. Your brain suddenly replays that embarrassing thing from 2017.", "prop": "bed", "difficulty": "Easy"},
    {"title": "Why You Say You Are Fine When You Are Not", "hook": "Someone asks, are you okay? You say, I'm fine. You are not fine.", "prop": "phone", "difficulty": "Medium"},
    {"title": "Why You Keep One Earphone Out", "hook": "You wear both earphones but one always stays out. Why?", "prop": "phone", "difficulty": "Easy"},
    {"title": "Why You Scroll Before Sleeping", "hook": "You said 5 more minutes. It's been 2 hours.", "prop": "bed", "difficulty": "Easy"},
    {"title": "Why You Rehearse Conversations in Shower", "hook": "You win every argument in the shower. Every single one.", "prop": "door", "difficulty": "Medium"},
]

def get_trending_score_youtube(topic_title):
    try:
        import requests
        key = CONFIG.get("YOUTUBE_API_KEY", "")
        if not key or "PASTE" in key:
            return random.randint(55, 88)
        url = "https://www.googleapis.com/youtube/v3/search"
        params = {"part": "snippet", "q": topic_title, "type": "video", "videoDuration": "short", "maxResults": 5, "key": key, "regionCode": "US", "relevanceLanguage": "en"}
        r = requests.get(url, timeout=10).json()
        count = len(r.get("items", []))
        return 60 + count*5 + random.randint(0, 10)
    except:
        return random.randint(55, 88)

def generate_topics_via_gemini():
    try:
        import google.generativeai as genai
        key = CONFIG.get("GEMINI_API_KEY", "")
        if not key or "PASTE" in key:
            raise Exception("No Gemini key")
        genai.configure(api_key=key)
        model = genai.GenerativeModel("gemini-2.0-flash")
        prompt = RESEARCHER_PROMPT + "\nGenerate 10 topics in JSON list with fields: title, hook, prop, difficulty. Prop is one of phone, fridge, car, bed, door."
        resp = model.generate_content(prompt)
        txt = resp.text
        m = re.findall(r'"title"\s*:\s*"([^"]+)"', txt)
        if len(m) >= 5:
            topics = []
            for t in m[:10]:
                topics.append({"title": t, "hook": f"You know this feeling, right? {t}", "prop": "phone", "difficulty": "Easy"})
            return topics
        raise Exception("parse fail")
    except Exception as e:
        print(f"Gemini nahi chala ({e}), fallback topics use kar raha hu")
        return FALLBACK_TOPICS

def choose_best_topic():
    topics = generate_topics_via_gemini()
    scored = []
    for tp in topics:
        hook = random.randint(7, 10)
        prod = 10 if tp.get("difficulty") == "Easy" else 8
        ever = 9
        loop = random.randint(7, 10)
        trending = get_trending_score_youtube(tp["title"])
        total = hook + prod + ever + loop + (trending/20)
        scored.append({**tp, "hook_score": hook, "prod": prod, "ever": ever, "loop": loop, "trending": trending, "total": round(total, 1)})
    scored.sort(key=lambda x: x["total"], reverse=True)
    print("\n=== TOP 10 RANKING ===")
    for i, s in enumerate(scored, 1):
        print(f"{i}. {s['title']} - Total {s['total']} | Trending {s['trending']}")
    best = scored[0]
    print(f"\n>>> BEST CHUNA: {best['title']}")
    return best, scored

def generate_script_for_topic(topic):
    try:
        import google.generativeai as genai
        key = CONFIG.get("GEMINI_API_KEY", "")
        if key and "PASTE" not in key:
            genai.configure(api_key=key)
            model = genai.GenerativeModel("gemini-2.0-flash")
            p = f"""Write a 40-second YouTube Shorts script for title: {topic['title']}
            Target: USA, American English, male voice en-US-ChristopherNeural
            Style: Fast micro-storytelling, hook in first 3 sec: {topic['hook']}
            Structure: Hook (0-3s), Setup (3-10s), Twist/Psychology (10-28s), Payoff + Loop (28-40s)
            Last sentence must connect back to first sentence for loop.
            Keep 95-110 words, pure US English, no Hinglish. Return only spoken script."""
            resp = model.generate_content(p)
            script = resp.text.strip()
            if len(script) > 100:
                return script
    except Exception as e:
        print(f"Gemini script fail: {e}")
    title = topic["title"]
    hook = topic["hook"]
    script = f"""{hook}
You think it is just you. It is not.
Your brain does this on purpose. It is trying to save energy, or protect you, or it is just confused by too much information.
Here is what is happening. When this happens, your brain is running a shortcut. A psychological shortcut that made sense thousands of years ago, but today it just feels weird.
That is why you do it again and again, even when you know it makes no sense.
You are not broken. Your brain is just doing its job.
{hook}"""
    return script

def make_metadata(topic, script):
    title = topic["title"][:48]
    desc = f"""{topic['hook']}

Why does this happen? In this Short we break down the real psychology behind it in 40 seconds.

#shorts #psychology #brain #mind #relatable #humanbehavior #usashorts
"""
    tags = ["shorts", "psychology", "brain", "human behavior", "relatable", "why", "mind", "usa"]
    return title, desc, tags

def generate_tts(script, out_mp3):
    import asyncio, edge_tts
    voice = CONFIG.get("VOICE", "en-US-ChristopherNeural")
    async def _run():
        comm = edge_tts.Communicate(script, voice, rate="+5%", pitch="-2Hz")
        await comm.save(str(out_mp3))
    asyncio.run(_run())
    print(f"TTS ho gaya: {out_mp3}")

HOODIE_COLORS = [(45,110,160), (180,50,50), (40,140,80), (120,60,160), (220,120,30), (30,30,40)]
BACKGROUNDS = ["day", "sunset", "night"]
PROP_MAP = {"phone": "phone", "mobile": "phone", "fridge": "fridge", "car": "car", "radio": "car", "bed": "bed", "sleep": "bed", "door": "door", "room": "door"}

def detect_props(script):
    low = script.lower()
    props = []
    for kw, prop in PROP_MAP.items():
        if kw in low and prop not in props:
            props.append(prop)
    return props[:2]

def draw_prop(draw, prop, x, y):
    if prop == "phone":
        draw.rounded_rectangle([x, y, x+70, y+130], radius=14, fill=(20,20,20))
        draw.rectangle([x+8, y+15, x+62, y+110], fill=(180,230,255))
        draw.ellipse([x+28, y+115, x+42, y+125], fill=(255,255,255))
    elif prop == "fridge":
        draw.rounded_rectangle([x, y, x+90, y+160], radius=10, fill=(200,200,200))
        draw.line([(x, y+70), (x+90, y+70)], fill=(150,150,150), width=3)
        draw.rectangle([x+65, y+20, x+72, y+60], fill=(100,100,100))
    elif prop == "car":
        draw.rounded_rectangle([x, y, x+180, y+70], radius=16, fill=(180,30,30))
        draw.polygon([(x+30, y), (x+55, y-35), (x+125, y-35), (x+150, y)], fill=(160,25,25))
        draw.ellipse([x+20, y+50, x+60, y+85], fill=(20,20,20))
        draw.ellipse([x+120, y+50, x+160, y+85], fill=(20,20,20))
    elif prop == "bed":
        draw.rectangle([x, y, x+180, y+60], radius=8, fill=(120,80,50))
        draw.rectangle([x, y-20, x+50, y+10], fill=(255,255,255))
        draw.rectangle([x+10, y-10, x+170, y+20], fill=(200,220,255))
    elif prop == "door":
        draw.rectangle([x, y, x+90, y+170], fill=(120,80,40))
        draw.ellipse([x+70, y+85, x+78, y+93], fill=(255,200,0))

def create_2d_video(script, audio_path, out_mp4):
    from pydub import AudioSegment
    audio = AudioSegment.from_file(audio_path)
    duration = len(audio)/1000.0
    FPS = CONFIG.get("FPS", 24)
    W, H = CONFIG.get("VIDEO_W", 720), CONFIG.get("VIDEO_H", 1280)
    TOTAL = int(duration * FPS)
    print(f"Video bana raha hu: {duration:.1f} sec, {TOTAL} frames")
    random.seed(datetime.date.today().toordinal() + random.randint(0, 1000))
    hoodie = random.choice(HOODIE_COLORS)
    hoodie_dark = (max(0,hoodie[0]-15), max(0,hoodie[1]-20), max(0,hoodie[2]-25))
    bg_theme = random.choice(BACKGROUNDS)
    props = detect_props(script)
    print(f"Variation: hoodie={hoodie}, bg={bg_theme}, props={props}")
    try:
        FONT_BIG = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 30)
        FONT_SUB = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26)
        FONT_SIGN = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 18)
    except:
        FONT_BIG = FONT_SUB = FONT_SIGN = ImageFont.load_default()
    samples = np.array(audio.get_array_of_samples(), dtype=float)
    sr = audio.frame_rate
    spf = sr // FPS
    rms_list = []
    for i in range(TOTAL):
        ch = samples[i*spf:(i+1)*spf]
        rms_list.append(np.sqrt(np.mean(ch**2)) if len(ch)>0 else 0)
    max_rms = max(rms_list) if max(rms_list)>0 else 1
    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', script) if s.strip()]
    wc = [len(s.split()) for s in sentences]
    tot_w = sum(wc) or 1
    timings = []
    cum=0
    for s, w in zip(sentences, wc):
        st = cum/tot_w*duration; cum+=w; en=cum/tot_w*duration
        timings.append((st,en,s))
    base = Image.new("RGB", (W,H), (20,20,35))
    bd = ImageDraw.Draw(base, "RGBA")
    if bg_theme=="day":
        sky_top, sky_bot = (80,140,220), (180,220,255)
    elif bg_theme=="night":
        sky_top, sky_bot = (10,10,30), (40,30,70)
    else:
        sky_top, sky_bot = (30,35,80), (170,120,70)
    for y in range(0, 750):
        r = int(sky_top[0] + (sky_bot[0]-sky_top[0])*y/750)
        g = int(sky_top[1] + (sky_bot[1]-sky_top[1])*y/750)
        b = int(sky_top[2] + (sky_bot[2]-sky_top[2])*y/750)
        bd.line([(0,y),(W,y)], fill=(r,g,b))
    if bg_theme=="night":
        bd.ellipse([540,100,630,190], fill=(240,240,240))
    else:
        bd.ellipse([525,115,635,225], fill=(255,210,90))
    for bx, bw, bh, col in [(0,140,320,(90,80,100)), (150,160,420,(110,95,115)), (480,140,350,(85,75,95)), (620,100,280,(100,85,105))]:
        bd.rectangle([bx,750-bh,bx+bw,750], fill=col)
        for wx in range(bx+12,bx+bw-20,28):
            for wy in range(750-bh+20,720,42):
                if (wx+wy)%3==0:
                    bd.rectangle([wx,wy,wx+16,wy+22], fill=(255,220,120) if bg_theme!="day" else (180,220,255))
                else:
                    bd.rectangle([wx,wy,wx+16,wy+22], fill=(60,60,80))
    bd.rectangle([60,600,330,940], fill=(165,95,70))
    bd.polygon([(40,600),(195,490),(350,600)], fill=(90,35,28))
    bd.rectangle([170,760,230,940], fill=(70,40,20))
    bd.rectangle([350,640,520,700], fill=(30,30,40))
    bd.text((435,670), "COFFEE", font=FONT_SIGN, fill=(255,220,80), anchor="mm")
    bd.rectangle([350,700,520,940], fill=(200,180,150))
    bd.rectangle([580,550,590,940], fill=(40,40,40))
    bd.ellipse([565,550,605,585], fill=(255,250,200))
    bd.rectangle([610,780,630,960], fill=(90,60,30))
    bd.ellipse([550,650,690,800], fill=(35,95,45))
    bd.rounded_rectangle([380,880,650,960], radius=18, fill=(180,30,30))
    bd.ellipse([410,935,460,970], fill=(20,20,20))
    bd.ellipse([560,935,610,970], fill=(20,20,20))
    bd.rectangle([0,960,W,1020], fill=(180,180,180))
    bd.rectangle([0,1020,W,1080], fill=(55,55,60))
    for lx in range(0,W,80):
        bd.rectangle([lx,1045,lx+45,1055], fill=(255,220,0))
    bd.rectangle([0,1080,W,H], fill=(70,110,60))

    def draw_char(draw, cx, cy, fi, mouth_open, blink, surprised):
        draw.ellipse([cx-90,cy-8,cx+90,cy+18], fill=(0,0,0))
        draw.line([(cx-22,cy-115),(cx-22,cy-8)], fill=(40,60,110), width=20)
        draw.line([(cx+22,cy-115),(cx+22,cy-8)], fill=(35,50,95), width=20)
        draw.rounded_rectangle([cx-42,cy-14,cx-2,cy+10], radius=8, fill=(25,25,25))
        draw.rounded_rectangle([cx+2,cy-14,cx+42,cy+10], radius=8, fill=(25,25,25))
        draw.rounded_rectangle([cx-68,cy-260,cx+68,cy-115], radius=30, fill=hoodie)
        draw.rounded_rectangle([cx+28,cy-260,cx+68,cy-115], radius=28, fill=hoodie_dark)
        draw.rounded_rectangle([cx-35,cy-170,cx+35,cy-130], radius=10, fill=hoodie_dark)
        draw.text((cx,cy-148), "NY", font=FONT_SUB, fill=(255,255,255), anchor="mm")
        draw.rectangle([cx-18,cy-290,cx+18,cy-255], fill=(240,190,150))
        sway = math.sin(fi*0.18)*5
        draw.line([(cx-60,cy-240),(cx-80-sway,cy-155)], fill=hoodie, width=22)
        draw.line([(cx+60,cy-240),(cx+85+sway,cy-180)], fill=hoodie, width=22)
        draw.ellipse([cx-92-sway,cy-167,cx-68-sway,cy-143], fill=(255,205,160))
        draw.ellipse([cx+73+sway,cy-192,cx+97+sway,cy-168], fill=(255,205,160))
        hx, hy = cx, cy-380+int(math.sin(fi*0.12)*3)
        hrx, hry = 95,112
        draw.ellipse([hx-hrx,hy-hry,hx+hrx,hy+hry], fill=(255,205,160))
        draw.pieslice([hx-hrx,hy-hry,hx+hrx,hy+hry], start=270, end=90, fill=(235,175,130))
        draw.pieslice([hx-hrx-8,hy-hry-12,hx+hrx+8,hy+hry], start=170, end=370, fill=(25,18,12))
        for hxx in range(-70,75,18):
            draw.line([(hx+hxx,hy-hry+8),(hx+hxx+8,hy-hry+42)], fill=(45,30,18), width=3)
        eye_y = hy-5; eye_r = 20 if surprised else 17
        if blink:
            draw.arc([hx-55,eye_y-8,hx-15,eye_y+8], start=0, end=180, fill=(0,0,0), width=4)
            draw.arc([hx+15,eye_y-8,hx+55,eye_y+8], start=0, end=180, fill=(0,0,0), width=4)
        else:
            for side in [-1,1]:
                ex = hx+side*38
                draw.ellipse([ex-eye_r,eye_y-eye_r+4,ex+eye_r,eye_y+eye_r+4], fill=(255,255,255))
                draw.ellipse([ex-9,eye_y-7,ex+9,eye_y+11], fill=(45,100,180))
                draw.ellipse([ex-5,eye_y-3,ex+5,eye_y+7], fill=(0,0,0))
                draw.ellipse([ex+3,eye_y-6,ex+8,eye_y-1], fill=(255,255,255))
        draw.line([(hx,eye_y+18),(hx-6,eye_y+42)], fill=(200,140,100), width=4)
        my = hy+62
        if mouth_open>3:
            draw.ellipse([hx-32,my,hx+32,my+mouth_open], fill=(120,25,25), outline=(0,0,0), width=2)
            draw.rectangle([hx-28,my+1,hx+28,my+10], fill=(255,255,255))
        else:
            draw.line([(hx-28,my+8),(hx+28,my+8)], fill=(120,40,40), width=4)

    silent_path = str(out_mp4).replace(".mp4","_silent.mp4")
    writer = cv2.VideoWriter(silent_path, cv2.VideoWriter_fourcc(*'mp4v'), FPS, (W,H))
    for i in range(TOTAL):
        t = i/FPS
        img = base.copy()
        draw = ImageDraw.Draw(img, "RGBA")
        cloud_x = (i*1.0)%800-100
        for cx0, cy0 in [(cloud_x,150),(cloud_x+280,100)]:
            if -100<cx0<720:
                draw.ellipse([cx0,cy0,cx0+140,cy0+34], fill=(255,255,255,90))
        if props:
            for pi, pr in enumerate(props):
                px = 30 + pi*120 if pi==0 else 550
                py = 780
                draw_prop(draw, pr, px, py)
        cur=""
        for s,e,txt in timings:
            if s<=t<e:
                cur=txt; break
        if not cur and timings:
            cur=timings[-1][2]
        rms = rms_list[i]
        mouth = 0 if rms<400 else min(26,(rms/max_rms)*30)
        surprised = (t<4)
        blink = (i%80)<4
        draw_char(draw, 360, 1020, i, mouth, blink, surprised)
        draw.rounded_rectangle([30,30,W-30,92], radius=16, fill=(0,0,0,180))
        draw.text((W//2,61), "WHY DOES THIS HAPPEN?", font=FONT_BIG, fill=(255,255,255), anchor="mm")
        lines = textwrap.wrap(cur, width=32)
        box_h = 62+len(lines)*36
        box_y0=1105
        draw.rounded_rectangle([30,box_y0,W-30,box_y0+box_h], radius=18, fill=(0,0,0,210))
        y=box_y0+32
        for line in lines:
            draw.text((W//2,y), line, font=FONT_SUB, fill=(255,220,0), anchor="mm")
            y+=36
        prog=(i+1)/TOTAL
        draw.rectangle([30,1215,W-30,1232], fill=(60,60,60))
        draw.rectangle([30,1215,30+int((W-60)*prog),1232], fill=(255,50,50))
        writer.write(cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR))
    writer.release()
    subprocess.run(["ffmpeg","-y","-i",silent_path,"-i",str(audio_path),"-c:v","copy","-c:a","aac","-shortest",str(out_mp4)], capture_output=True)
    print(f"Video done: {out_mp4}")

def next_930_ist():
    import pytz
    ist = pytz.timezone("Asia/Kolkata")
    now = datetime.datetime.now(ist)
    target = now.replace(hour=21, minute=30, second=0, microsecond=0)
    if now >= target:
        target += datetime.timedelta(days=1)
    return target.isoformat()

def upload_and_schedule(video_path, title, desc, tags):
    publish_at = next_930_ist()
    print(f"Schedule kar raha hu: {publish_at} IST (9:30 PM)")
    try:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        import pickle
        SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
        creds=None
        token_file = BASE / "token.pickle"
        if token_file.exists():
            creds = pickle.loads(token_file.read_bytes())
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(str(BASE / CONFIG["YOUTUBE_CLIENT_SECRETS"]), SCOPES)
                creds = flow.run_local_server(port=0)
            token_file.write_bytes(pickle.dumps(creds))
        yt = build("youtube","v3",credentials=creds)
        body = {"snippet": {"title": title, "description": desc, "tags": tags, "categoryId": "27", "defaultLanguage": "en", "defaultAudioLanguage": "en-US"},
                "status": {"privacyStatus": "private", "publishAt": publish_at, "selfDeclaredMadeForKids": False}}
        media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True)
        req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
        resp = req.execute()
        print(f"UPLOAD + SCHEDULE DONE: https://youtube.com/watch?v={resp['id']} at {publish_at}")
        return resp['id']
    except Exception as e:
        print(f"Upload fail (API key / login check karo): {e}")
        print(f"Video local me ready hai: {video_path}, manually 9:30 pe schedule kar lo")
        return None

def main():
    print("=== NAYA SYSTEM START - Purana wala fek diya ===")
    best, all_topics = choose_best_topic()
    script = generate_script_for_topic(best)
    print(f"\nSCRIPT:\n{script}\n")
    title, desc, tags = make_metadata(best, script)
    print(f"TITLE: {title}\nDESC: {desc}\nTAGS: {tags}")
    date_str = datetime.date.today().isoformat()
    mp3 = OUT_DIR / f"voice_{date_str}.mp3"
    mp4 = OUT_DIR / f"short_{date_str}.mp4"
    generate_tts(script, mp3)
    create_2d_video(script, mp3, mp4)
    upload_and_schedule(mp4, title, desc, tags)
    print("=== DONE - Kal 9:30 PM IST pe video jayegi ===")

if __name__ == "__main__":
    main()
