"""Synthesize the same French sentences with one engine; writes samples/<engine>.wav (24 kHz mono)."""
import sys, os, wave, subprocess, numpy as np
ENGINE = sys.argv[1]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out"); os.makedirs(OUT, exist_ok=True)
TEXTS = ["Numéro 3. Le miel ne se périme jamais. On en a retrouvé dans des tombes égyptiennes.",
         "Faux ! Les chauves-souris voient, et beaucoup chassent aussi grâce à l'écholocation.",
         "Le 27 août 1896, une guerre éclate entre le Royaume-Uni et Zanzibar."]
SR = 24000

def save(name, chunks):
    a = np.concatenate([np.concatenate([c, np.zeros(int(SR * 0.6), np.float32)]) for c in chunks])
    a = np.clip(a / (np.max(np.abs(a)) or 1) * 0.9, -1, 1)
    with wave.open(f"{OUT}/{name}.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((a * 32767).astype(np.int16).tobytes())
    print("wrote", name)

def resample(path):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-ar", str(SR), "-ac", "1", path + ".24k.wav"], check=True)
    with wave.open(path + ".24k.wav") as w: return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32767

if ENGINE == "piper":
    from piper import PiperVoice, SynthesisConfig
    for key, model, spk in [("piper-siwis", "fr_FR-siwis-medium", None), ("piper-upmc-pierre", "fr_FR-upmc-medium", 1), ("piper-upmc-jessica", "fr_FR-upmc-medium", 0), ("piper-tom", "fr_FR-tom-medium", None)]:
        v = PiperVoice.load(f"models/{model}.onnx"); ch = []
        for i, t in enumerate(TEXTS):
            p = f"/tmp/{key}{i}.wav"
            with wave.open(p, "wb") as wf:
                v.synthesize_wav(t, wf, syn_config=SynthesisConfig(speaker_id=spk, length_scale=0.95))
            ch.append(resample(p))
        save(key, ch)
elif ENGINE == "kokoro":
    from kokoro import KPipeline
    kp = KPipeline(lang_code="f")
    save("kokoro-siwis", [np.concatenate([np.asarray(a, np.float32) for _, _, a in kp(t, voice="ff_siwis", speed=1.0)]) for t in TEXTS])
elif ENGINE == "melo":
    from melo.api import TTS
    m = TTS(language="FR", device="cpu"); ch = []
    for i, t in enumerate(TEXTS):
        p = f"/tmp/melo{i}.wav"; m.tts_to_file(t, m.hps.data.spk2id["FR"], p, speed=1.0); ch.append(resample(p))
    save("melo-fr", ch)
elif ENGINE == "chatterbox3":
    import torchaudio
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    for key, ref in [("E-femme-ref-jessica", "ref_jessica.wav"), ("F-femme-ref-siwis", "ref_siwis.wav")]:
        ch = []
        for i, t in enumerate(TEXTS):
            wav = m.generate(t, language_id="fr", audio_prompt_path=ref)
            p = f"/tmp/{key}{i}.wav"; torchaudio.save(p, wav, m.sr); ch.append(resample(p))
        save(key, ch)
elif ENGINE == "chatterbox2":
    import torch, torchaudio
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    def gen(ref):
        ch = []
        for i, t in enumerate(TEXTS):
            wav = m.generate(t, language_id="fr", audio_prompt_path=ref) if ref else m.generate(t, language_id="fr")
            p = f"/tmp/g{i}.wav"; torchaudio.save(p, wav, m.sr); ch.append(resample(p))
        return ch
    def lower(chunks, f):
        out = []
        for i, c in enumerate(chunks):
            p = f"/tmp/l{i}.wav"
            with wave.open(p, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(c, -1, 1) * 32767).astype(np.int16).tobytes())
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", p, "-af", f"rubberband=pitch={f}", "-ar", str(SR), p + ".o.wav"], check=True)
            with wave.open(p + ".o.wav") as w: out.append(np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32767)
        return out
    d = gen(None)
    save("A-chatterbox-un-peu-plus-grave", lower(d, 0.92))
    save("B-chatterbox-plus-grave", lower(d, 0.85))
    if os.path.exists("ref_pierre.wav"):
        p = gen("ref_pierre.wav")
        save("C-chatterbox-voix-masculine", p)
        save("D-chatterbox-voix-masculine-plus-grave", lower(p, 0.92))
elif ENGINE == "chatterbox":
    import torch, torchaudio
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    for key, ref in [("chatterbox-defaut", None), ("chatterbox-ref-siwis", "ref_fr.wav")]:
        if ref and not os.path.exists(ref): continue
        ch = []
        for i, t in enumerate(TEXTS):
            wav = m.generate(t, language_id="fr", audio_prompt_path=ref) if ref else m.generate(t, language_id="fr")
            p = f"/tmp/{key}{i}.wav"; torchaudio.save(p, wav, m.sr); ch.append(resample(p))
        save(key, ch)
