import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Check,
  Copy,
  Download,
  Film,
  Info,
  Loader2,
  Moon,
  Music,
  Play,
  RefreshCw,
  Sparkles,
  Upload,
  Volume2,
  Wand2,
} from 'lucide-react';
import { api } from './api.js';

const DEFAULT_CATS = [
  'Missing someone',
  'Love',
  'Love failure',
  'Loneliness',
  'Life motivation',
  'Mother love',
  'Silent love',
  'Memories',
  'Night thoughts',
];

const DEFAULT_THEMES = [
  'Moonlight and stars',
  'Beautiful moving clouds',
  'Emotional sunset',
  'Rain on windows',
  'Lonely beach',
  'Misty mountains',
  'Empty roads',
  'Ocean waves',
  'Silhouette of a lonely person',
  'Beautiful Tamil Nadu landscapes',
];

export default function App() {
  const [tab, setTab] = useState('create'); // create | scenes | library
  const [opts, setOpts] = useState(null);
  const [projects, setProjects] = useState([]);
  const [activeProject, setActiveProject] = useState(null);

  // Form state
  const [topic, setTopic] = useState('Missing someone under the moonlight');
  const [category, setCategory] = useState('Missing someone');
  const [durationSec, setDurationSec] = useState(20);
  const [visualTheme, setVisualTheme] = useState('Moonlight and stars');
  const [visualProvider, setVisualProvider] = useState('auto');
  const [lightweightMode, setLightweightMode] = useState(true);
  const [voiceId, setVoiceId] = useState('male_emotional');
  const [voiceSpeed, setVoiceSpeed] = useState(0.92);
  const [musicCategory, setMusicCategory] = useState('Emotional piano');
  const [musicFile, setMusicFile] = useState('');

  // Draft poetry state (editable before render)
  const [titleTa, setTitleTa] = useState('');
  const [scenes, setScenes] = useState([]);
  const [captionTa, setCaptionTa] = useState('');
  const [hashtags, setHashtags] = useState([]);
  const [poetryMeta, setPoetryMeta] = useState('');

  // UI feedback states
  const [busyPoetry, setBusyPoetry] = useState(false);
  const [busyVoice, setBusyVoice] = useState(false);
  const [busyRender, setBusyRender] = useState(false);
  const [regenIdx, setRegenIdx] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [copiedKey, setCopiedKey] = useState('');
  const [showProv, setShowProv] = useState(false);
  const [deferredInstall, setDeferredInstall] = useState(null);
  const audioRef = useRef(null);

  const loadBootstrap = async () => {
    try {
      const [o, p] = await Promise.all([api.getOptions(), api.listProjects()]);
      setOpts(o);
      setProjects(p);
      if (p.length > 0 && !activeProject) {
        setActiveProject(p[0]);
        setTitleTa(p[0].title_ta || '');
        setScenes(p[0].scenes || []);
        setCaptionTa(p[0].caption_ta || '');
        setHashtags(p[0].hashtags || []);
      }
    } catch (err) {
      setError(`Backend unreachable: ${err.message}`);
    }
  };

  useEffect(() => {
    loadBootstrap();
    const handler = (e) => {
      e.preventDefault();
      setDeferredInstall(e);
    };
    window.addEventListener('beforeinstallprompt', handler);
    return () => window.removeEventListener('beforeinstallprompt', handler);
  }, []);

  // Poll rendering project until ready/error
  useEffect(() => {
    if (!activeProject || activeProject.status !== 'generating') return;
    const t = setInterval(async () => {
      try {
        const updated = await api.getProject(activeProject.id);
        setActiveProject(updated);
        setProjects((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
        if (updated.status === 'ready') {
          setBusyRender(false);
          setNotice('Your 9:16 Tamil Poetry Reel is ready to preview and download!');
          setTab('library');
        } else if (updated.status === 'error') {
          setBusyRender(false);
          setError(updated.error_message || 'Video rendering failed.');
        }
      } catch (err) {
        setError(err.message);
      }
    }, 1800);
    return () => clearInterval(t);
  }, [activeProject?.id, activeProject?.status]);

  const flashNotice = (msg) => {
    setNotice(msg);
    setError('');
    setTimeout(() => setNotice(''), 4000);
  };

  const handleInstallPwa = async () => {
    if (!deferredInstall) return;
    deferredInstall.prompt();
    await deferredInstall.userChoice;
    setDeferredInstall(null);
  };

  const handleGeneratePoetry = async () => {
    if (!topic.trim()) {
      setError('Enter a topic first.');
      return;
    }
    setBusyPoetry(true);
    setError('');
    try {
      const res = await api.generatePoetry({
        topic: topic.trim(),
        category,
        duration_sec: durationSec,
        visual_theme: visualTheme,
        provider: 'auto',
      });
      setTitleTa(res.title_ta);
      setScenes(res.scenes);
      setCaptionTa(res.caption_ta);
      setHashtags(res.hashtags);
      setPoetryMeta(`${res.provider_used} • ${res.model_used}`);
      setActiveProject(null);
      flashNotice(`Generated ${res.scenes.length} conversational Tamil scenes!`);
      setTab('scenes');
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyPoetry(false);
    }
  };

  const handlePreviewVoice = async () => {
    setBusyVoice(true);
    setError('');
    try {
      const sampleText =
        scenes[0]?.text_ta ||
        'இந்த நிலா வெளிச்சத்துல உன் நினைவு மட்டும் தூங்கவே மாட்டேங்குது.';
      const res = await api.previewVoice({
        text_ta: sampleText,
        voice_id: voiceId,
        speed: voiceSpeed,
        provider: 'auto',
      });
      if (audioRef.current) {
        audioRef.current.src = `${res.audio_url}?t=${Date.now()}`;
        await audioRef.current.play();
      }
      flashNotice(`Playing preview (${res.provider_used} • ${res.duration_sec.toFixed(1)}s)`);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyVoice(false);
    }
  };

  const handleUploadMusic = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const res = await api.uploadMusic(file);
      setMusicFile(res.filename);
      setOpts((prev) =>
        prev
          ? { ...prev, local_music_files: Array.from(new Set([...(prev.local_music_files || []), res.filename])) }
          : prev
      );
      flashNotice(`Uploaded music: ${res.filename}`);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleGenerateVideo = async () => {
    setBusyRender(true);
    setError('');
    try {
      let project = activeProject;
      const payload = {
        topic: topic.trim() || 'Moonlight memories',
        category,
        duration_sec: durationSec,
        voice_id: voiceId,
        voice_speed: voiceSpeed,
        visual_theme: visualTheme,
        visual_provider: visualProvider,
        lightweight_mode: lightweightMode,
        music_category: musicCategory,
        music_file: musicFile || null,
        title_ta: titleTa || undefined,
        scenes: scenes.length > 0 ? scenes : undefined,
        caption_ta: captionTa || undefined,
        hashtags: hashtags.length > 0 ? hashtags : undefined,
      };
      if (!project || project.status === 'ready') {
        project = await api.createProject(payload);
      } else {
        project = await api.updateProject(project.id, {
          title_ta: titleTa,
          scenes,
          voice_id: voiceId,
          voice_speed: voiceSpeed,
          visual_theme: visualTheme,
          visual_provider: visualProvider,
          lightweight_mode: lightweightMode,
          music_category: musicCategory,
          music_file: musicFile || null,
          duration_sec: durationSec,
          caption_ta: captionTa,
          hashtags,
        });
      }
      const started = await api.renderProject(project.id);
      setActiveProject(started);
      setProjects((prev) => [started, ...prev.filter((x) => x.id !== started.id)]);
      setScenes(started.scenes || scenes);
      setTab('scenes');
    } catch (err) {
      setBusyRender(false);
      setError(err.message);
    }
  };

  const handleRegenerateScene = async (scene) => {
    setRegenIdx(scene.index);
    setError('');
    try {
      let proj = activeProject;
      if (!proj) {
        proj = await api.createProject({
          topic: topic.trim() || 'Moonlight memories',
          category,
          duration_sec: durationSec,
          voice_id: voiceId,
          voice_speed: voiceSpeed,
          visual_theme: visualTheme,
          visual_provider: visualProvider,
          lightweight_mode: lightweightMode,
          music_category: musicCategory,
          title_ta: titleTa || undefined,
          scenes,
          caption_ta: captionTa || undefined,
          hashtags,
        });
      }
      const updated = await api.regenerateScene(proj.id, scene.index, {
        text_ta: scene.text_ta,
        visual_theme: scene.visual_theme,
        visual_prompt: scene.visual_prompt,
        visual_provider: visualProvider,
        rain_intensity: scene.visual_theme === 'Rain on windows' ? 0.65 : 0.0,
        regenerate_audio: true,
        regenerate_image: true,
      });
      setActiveProject(updated);
      setScenes(updated.scenes);
      setProjects((prev) => [updated, ...prev.filter((x) => x.id !== updated.id)]);
      flashNotice(`Scene ${scene.index + 1} visual & Tamil voice regenerated!`);
    } catch (err) {
      setError(err.message);
    } finally {
      setRegenIdx(null);
    }
  };

  const copyText = async (key, text) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(''), 1800);
    } catch {
      setError('Copy failed — long press the text to copy.');
    }
  };

  const updateSceneField = (idx, key, val) => {
    setScenes((prev) => prev.map((s) => (s.index === idx ? { ...s, [key]: val } : s)));
  };

  const hashtagText = useMemo(() => hashtags.join(' '), [hashtags]);
  const fullPostText = useMemo(() => `${captionTa}\n\n${hashtagText}`.trim(), [captionTa, hashtagText]);

  const categories = opts?.categories || DEFAULT_CATS;
  const themes = opts?.visual_themes || DEFAULT_THEMES;
  const voices = opts?.voices || [];
  const musicCats = opts?.music_categories || [
    'Emotional piano',
    'Piano, strings and ocean',
    'Romantic flute',
    'Sad violin',
    'Ambient cinematic',
    'Rain and ocean ambience',
  ];

  return (
    <div className="relative min-h-dvh text-slate-100 pb-28">
      <div className="starfield fixed inset-0 z-0" />
      <audio ref={audioRef} className="hidden" />

      {/* Top Night-Sky Header */}
      <header className="sticky top-0 z-20 px-4 pt-4 pb-3 backdrop-blur-xl bg-night-950/75 border-b border-blue-200/10">
        <div className="max-w-lg mx-auto flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-gradient-to-br from-blue-300/25 via-indigo-400/20 to-amber-200/20 border border-blue-200/25 flex items-center justify-center shadow-lg shadow-blue-500/10">
              <Moon className="w-5 h-5 text-amber-200 fill-amber-200/80" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-white leading-tight">
                Sky Lover AI
              </h1>
              <p className="text-[11px] text-blue-200/70">Tamil Poetry Reels • 9:16 Full HD</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {deferredInstall && (
              <button
                onClick={handleInstallPwa}
                className="px-3 py-1.5 rounded-full text-xs font-semibold bg-amber-300/20 text-amber-200 border border-amber-200/35 active:scale-95 transition"
              >
                Install App
              </button>
            )}
            <button
              onClick={() => setShowProv((v) => !v)}
              aria-label="Provider info"
              className="w-9 h-9 rounded-full bg-white/5 border border-white/10 flex items-center justify-center text-blue-200"
            >
              <Info className="w-4 h-4" />
            </button>
          </div>
        </div>
      </header>

      <main className="relative z-10 max-w-lg mx-auto px-4 pt-4 space-y-4">
        {/* Live Notices & Errors */}
        {error && (
          <div className="rounded-2xl bg-rose-500/15 border border-rose-400/30 px-4 py-3 text-sm text-rose-100">
            {error}
          </div>
        )}
        {notice && (
          <div className="rounded-2xl bg-emerald-500/15 border border-emerald-300/30 px-4 py-3 text-sm text-emerald-100">
            {notice}
          </div>
        )}

        {/* Active Render Progress Banner */}
        {activeProject?.status === 'generating' && (
          <div className="glass-card rounded-3xl p-4 space-y-2.5 border-amber-200/25">
            <div className="flex items-center justify-between text-xs font-medium">
              <span className="flex items-center gap-2 text-amber-200">
                <Loader2 className="w-4 h-4 animate-spin" />
                {activeProject.progress_message || 'Rendering video...'}
              </span>
              <span className="text-blue-200">{activeProject.progress}%</span>
            </div>
            <div className="w-full h-2 rounded-full bg-white/10 overflow-hidden">
              <div
                className="h-full rounded-full bg-gradient-to-r from-blue-300 via-sky-200 to-amber-200 transition-all duration-500"
                style={{ width: `${Math.max(4, activeProject.progress)}%` }}
              />
            </div>
          </div>
        )}

        {/* Provider / Free Open-Source Info Drawer */}
        {showProv && (
          <div className="glass-card rounded-3xl p-4 text-xs text-slate-300 space-y-2">
            <p className="font-semibold text-white">Open-Source Pipeline & Disclosures</p>
            <ul className="space-y-1 list-disc list-inside text-slate-300/90">
              <li>Poetry: Ollama / OpenAI-compat / HF Inference or built-in conversational Tamil composer.</li>
              <li>Visuals: Procedural Cinema (watermark-free), AI Horde (free GPU cluster), ComfyUI, or HF Inference. Pollinations free tier adds a corner mark so it is disabled by default.</li>
              <li>Voice: Free online neural Tamil TTS (`edge-tts` Valluvar/Pallavi) with WordBoundary sync, or optional remote AI4Bharat Indic Parler-TTS server.</li>
              <li>Music: Original procedural stereo synthesis (piano, flute, violin, ambient, rain/ocean) with sidechain ducking.</li>
              <li>No Gemini video generation. No application watermarks. Zero hardcoded API keys.</li>
            </ul>
          </div>
        )}

        {/* TAB 1: CREATE */}
        {tab === 'create' && (
          <div className="space-y-4">
            {/* Topic & Category */}
            <section className="glass-card rounded-3xl p-4 space-y-3.5">
              <label className="block space-y-1.5">
                <span className="text-xs font-semibold uppercase tracking-wider text-blue-200/80">
                  Reel Topic
                </span>
                <textarea
                  rows={2}
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  placeholder="e.g. Missing someone under the moonlight"
                  className="w-full rounded-2xl bg-night-950/70 border border-blue-200/20 px-4 py-3 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-amber-200/60"
                />
              </label>

              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-blue-200/80 mb-2">
                  Emotion Category
                </p>
                <div className="flex flex-wrap gap-2">
                  {categories.map((cat) => (
                    <button
                      key={cat}
                      onClick={() => setCategory(cat)}
                      className={`px-3 py-2 rounded-full text-xs font-medium transition active:scale-95 ${
                        category === cat
                          ? 'bg-amber-200 text-night-950 font-semibold shadow-sm'
                          : 'bg-white/5 text-slate-200 border border-white/10'
                      }`}
                    >
                      {cat}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-blue-200/80 mb-2">
                  Duration (9:16 Vertical)
                </p>
                <div className="grid grid-cols-5 gap-2">
                  {[15, 20, 30, 45, 60].map((d) => (
                    <button
                      key={d}
                      onClick={() => setDurationSec(d)}
                      className={`py-2.5 rounded-2xl text-xs font-semibold transition active:scale-95 ${
                        durationSec === d
                          ? 'bg-blue-200 text-night-950'
                          : 'bg-white/5 text-slate-200 border border-white/10'
                      }`}
                    >
                      {d}s
                    </button>
                  ))}
                </div>
              </div>

              <button
                onClick={handleGeneratePoetry}
                disabled={busyPoetry}
                className="w-full py-3.5 rounded-2xl bg-gradient-to-r from-indigo-400 via-sky-300 to-amber-200 text-night-950 font-bold text-sm flex items-center justify-center gap-2 shadow-lg shadow-sky-400/20 active:scale-[0.98] transition disabled:opacity-60"
              >
                {busyPoetry ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
                Generate Tamil Poetry
              </button>
            </section>

            {/* Visual Style */}
            <section className="glass-card rounded-3xl p-4 space-y-3">
              <p className="text-xs font-semibold uppercase tracking-wider text-blue-200/80">
                Cinematic Visuals
              </p>
              <select
                value={visualTheme}
                onChange={(e) => setVisualTheme(e.target.value)}
                className="w-full rounded-2xl bg-night-950/70 border border-blue-200/20 px-4 py-3 text-sm text-white focus:outline-none"
              >
                {themes.map((t) => (
                  <option key={t} value={t} className="bg-night-900">
                    {t}
                  </option>
                ))}
              </select>

              <div className="grid grid-cols-2 gap-2.5">
                <select
                  value={visualProvider}
                  onChange={(e) => setVisualProvider(e.target.value)}
                  className="rounded-2xl bg-night-950/70 border border-blue-200/20 px-3 py-2.5 text-xs text-white"
                >
                  <option value="auto" className="bg-night-900">Auto (Best free)</option>
                  <option value="procedural_cinema" className="bg-night-900">Procedural Sky (Fast)</option>
                  <option value="ai_horde" className="bg-night-900">AI Horde (Free GPU)</option>
                  <option value="comfyui" className="bg-night-900">Remote ComfyUI</option>
                  <option value="hf_inference" className="bg-night-900">HF Inference</option>
                </select>
                <button
                  onClick={() => setLightweightMode((v) => !v)}
                  className={`rounded-2xl px-3 py-2.5 text-xs font-medium border transition ${
                    lightweightMode
                      ? 'bg-sky-300/15 border-sky-200/40 text-sky-100'
                      : 'bg-white/5 border-white/10 text-slate-300'
                  }`}
                >
                  Parallax + Clouds: {lightweightMode ? 'Fast' : 'Full AI'}
                </button>
              </div>
            </section>

            {/* Tamil Voice & Music */}
            <section className="glass-card rounded-3xl p-4 space-y-3.5">
              <div className="flex items-center justify-between">
                <p className="text-xs font-semibold uppercase tracking-wider text-blue-200/80 flex items-center gap-1.5">
                  <Volume2 className="w-3.5 h-3.5" /> Tamil Voice Narration
                </p>
                <button
                  onClick={handlePreviewVoice}
                  disabled={busyVoice}
                  className="px-3 py-1.5 rounded-full bg-white/10 border border-white/15 text-xs font-medium text-amber-100 flex items-center gap-1.5 active:scale-95 transition"
                >
                  {busyVoice ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
                  Preview Voice
                </button>
              </div>
              <select
                value={voiceId}
                onChange={(e) => setVoiceId(e.target.value)}
                className="w-full rounded-2xl bg-night-950/70 border border-blue-200/20 px-4 py-3 text-sm text-white"
              >
                {voices.length > 0 ? (
                  voices.map((v) => (
                    <option key={v.id} value={v.id} className="bg-night-900">
                      {v.label}
                    </option>
                  ))
                ) : (
                  <>
                    <option value="male_emotional" className="bg-night-900">Young Emotional Male (Valluvar)</option>
                    <option value="male_deep" className="bg-night-900">Deep Night-Sky Male</option>
                    <option value="female_romantic" className="bg-night-900">Soft Romantic Female (Pallavi)</option>
                    <option value="female_gentle" className="bg-night-900">Gentle Storytelling Female</option>
                  </>
                )}
              </select>

              <div className="flex items-center gap-3">
                <span className="text-xs text-slate-300 w-24">Speed {voiceSpeed.toFixed(2)}×</span>
                <input
                  type="range"
                  min="0.75"
                  max="1.20"
                  step="0.02"
                  value={voiceSpeed}
                  onChange={(e) => setVoiceSpeed(parseFloat(e.target.value))}
                  className="flex-1 accent-amber-200"
                />
              </div>

              <div className="pt-2 border-t border-white/10 space-y-2.5">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-semibold uppercase tracking-wider text-blue-200/80 flex items-center gap-1.5">
                    <Music className="w-3.5 h-3.5" /> Background Music
                  </p>
                  <label className="px-3 py-1 rounded-full bg-white/5 border border-white/15 text-[11px] text-blue-100 flex items-center gap-1 cursor-pointer">
                    <Upload className="w-3 h-3" /> Upload Track
                    <input type="file" accept="audio/*" className="hidden" onChange={handleUploadMusic} />
                  </label>
                </div>
                <select
                  value={musicCategory}
                  onChange={(e) => setMusicCategory(e.target.value)}
                  className="w-full rounded-2xl bg-night-950/70 border border-blue-200/20 px-4 py-3 text-sm text-white"
                >
                  {musicCats.map((m) => (
                    <option key={m} value={m} className="bg-night-900">
                      {m}
                    </option>
                  ))}
                </select>
                {(opts?.local_music_files?.length > 0 || musicFile) && (
                  <select
                    value={musicFile}
                    onChange={(e) => setMusicFile(e.target.value)}
                    className="w-full rounded-2xl bg-night-950/70 border border-blue-200/20 px-4 py-2.5 text-xs text-slate-200"
                  >
                    <option value="" className="bg-night-900">Use original AI procedural track</option>
                    {(opts?.local_music_files || []).map((f) => (
                      <option key={f} value={f} className="bg-night-900">
                        Custom: {f}
                      </option>
                    ))}
                  </select>
                )}
              </div>
            </section>

            {/* Primary CTA */}
            <button
              onClick={handleGenerateVideo}
              disabled={busyRender}
              className="w-full py-4 rounded-3xl bg-gradient-to-r from-amber-200 via-yellow-200 to-sky-200 text-night-950 font-extrabold text-sm flex items-center justify-center gap-2 shadow-xl shadow-amber-200/15 active:scale-[0.98] transition disabled:opacity-60"
            >
              {busyRender ? <Loader2 className="w-5 h-5 animate-spin" /> : <Wand2 className="w-5 h-5" />}
              Generate Complete 9:16 Video
            </button>
          </div>
        )}

        {/* TAB 2: SCENES & POETRY EDITOR */}
        {tab === 'scenes' && (
          <div className="space-y-4">
            <section className="glass-card rounded-3xl p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <p className="text-xs font-semibold uppercase tracking-wider text-blue-200/80">
                  Tamil Title & Poetry Scenes
                </p>
                {poetryMeta && (
                  <span className="text-[10px] px-2 py-0.5 rounded-full bg-white/10 text-blue-100">
                    {poetryMeta.split('•')[0]}
                  </span>
                )}
              </div>
              <input
                value={titleTa}
                onChange={(e) => setTitleTa(e.target.value)}
                placeholder="தமிழ் தலைப்பு"
                className="w-full font-tamil rounded-2xl bg-night-950/70 border border-blue-200/20 px-4 py-2.5 text-base font-semibold text-amber-100"
              />
              {scenes.length === 0 ? (
                <p className="text-sm text-slate-400 py-6 text-center">
                  Tap &ldquo;Generate Tamil Poetry&rdquo; on the Create tab to compose scenes.
                </p>
              ) : (
                <div className="space-y-3">
                  {scenes.map((sc) => (
                    <div
                      key={sc.index}
                      className="rounded-2xl bg-night-950/65 border border-blue-200/15 p-3.5 space-y-2.5"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-amber-200">Scene {sc.index + 1}</span>
                        <button
                          onClick={() => handleRegenerateScene(sc)}
                          disabled={regenIdx === sc.index}
                          className="px-2.5 py-1 rounded-full bg-white/10 text-[11px] text-sky-100 flex items-center gap-1 active:scale-95"
                        >
                          {regenIdx === sc.index ? (
                            <Loader2 className="w-3 h-3 animate-spin" />
                          ) : (
                            <RefreshCw className="w-3 h-3" />
                          )}
                          Regenerate Scene
                        </button>
                      </div>
                      <textarea
                        rows={2}
                        value={sc.text_ta}
                        onChange={(e) => updateSceneField(sc.index, 'text_ta', e.target.value)}
                        className="w-full font-tamil rounded-xl bg-night-900/90 border border-white/10 px-3 py-2 text-sm text-white leading-relaxed"
                      />
                      <div className="flex items-center gap-2">
                        <select
                          value={sc.visual_theme}
                          onChange={(e) => updateSceneField(sc.index, 'visual_theme', e.target.value)}
                          className="flex-1 rounded-xl bg-night-900/90 border border-white/10 px-2.5 py-2 text-xs text-slate-200"
                        >
                          {themes.map((t) => (
                            <option key={t} value={t} className="bg-night-900">
                              {t}
                            </option>
                          ))}
                        </select>
                        {activeProject?.id && sc.image_path && (
                          <img
                            src={`/api/projects/${activeProject.id}/scenes/${sc.index}/image?t=${activeProject.updated_at}`}
                            alt={`Scene ${sc.index + 1}`}
                            className="w-9 h-14 object-cover rounded-lg border border-white/20"
                          />
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Instagram Caption & Hashtags */}
            <section className="glass-card rounded-3xl p-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <p className="text-xs font-semibold uppercase tracking-wider text-blue-200/80">
                  Instagram Caption & Hashtags
                </p>
                <button
                  onClick={() => copyText('caption', fullPostText)}
                  className="px-2.5 py-1 rounded-full bg-white/10 text-[11px] text-amber-100 flex items-center gap-1"
                >
                  {copiedKey === 'caption' ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                  {copiedKey === 'caption' ? 'Copied' : 'Copy'}
                </button>
              </div>
              <textarea
                rows={3}
                value={captionTa}
                onChange={(e) => setCaptionTa(e.target.value)}
                className="w-full font-tamil rounded-2xl bg-night-950/70 border border-white/10 px-3 py-2 text-sm text-slate-100"
              />
              <p className="text-xs text-sky-200/90 leading-relaxed break-words">{hashtagText}</p>
            </section>

            <button
              onClick={handleGenerateVideo}
              disabled={busyRender || scenes.length === 0}
              className="w-full py-4 rounded-3xl bg-gradient-to-r from-amber-200 via-yellow-200 to-sky-200 text-night-950 font-extrabold text-sm flex items-center justify-center gap-2 disabled:opacity-50"
            >
              {busyRender ? <Loader2 className="w-5 h-5 animate-spin" /> : <Film className="w-5 h-5" />}
              Render 1080×1920 Reel MP4
            </button>
          </div>
        )}

        {/* TAB 3: LIBRARY & PREVIEW */}
        {tab === 'library' && (
          <div className="space-y-4">
            {projects.length === 0 ? (
              <div className="glass-card rounded-3xl p-8 text-center text-sm text-slate-400">
                No rendered Reels yet. Create your first moonlight Tamil poetry Reel!
              </div>
            ) : (
              projects.map((p) => (
                <article key={p.id} className="glass-card rounded-3xl p-4 space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h2 className="font-tamil font-bold text-base text-amber-100 leading-snug">
                        {p.title_ta}
                      </h2>
                      <p className="text-xs text-slate-400">
                        {p.category} • {p.duration_sec}s • {p.status}
                      </p>
                    </div>
                    <span className="text-[10px] px-2.5 py-1 rounded-full bg-white/10 text-blue-100 shrink-0">
                      9:16 MP4
                    </span>
                  </div>

                  {p.status === 'ready' && p.video_url && (
                    <>
                      <div className="w-full max-w-[300px] mx-auto rounded-2xl overflow-hidden border border-white/15 bg-black shadow-2xl">
                        <video
                          src={p.video_url}
                          poster={p.thumbnail_url || undefined}
                          controls
                          playsInline
                          preload="metadata"
                          className="w-full aspect-[9/16] object-cover"
                        />
                      </div>
                      <div className="flex gap-2">
                        <a
                          href={p.video_url}
                          download={`${p.id}.mp4`}
                          className="flex-1 py-3 rounded-2xl bg-amber-200 text-night-950 font-bold text-xs flex items-center justify-center gap-1.5 active:scale-95 transition"
                        >
                          <Download className="w-4 h-4" /> Download MP4
                        </a>
                        <button
                          onClick={() => {
                            setActiveProject(p);
                            setTitleTa(p.title_ta);
                            setScenes(p.scenes || []);
                            setCaptionTa(p.caption_ta || '');
                            setHashtags(p.hashtags || []);
                            setTopic(p.topic || '');
                            setTab('scenes');
                          }}
                          className="px-4 py-3 rounded-2xl bg-white/10 border border-white/15 text-xs font-semibold text-white"
                        >
                          Edit
                        </button>
                      </div>
                      <p className="text-[10px] text-slate-400 leading-relaxed">
                        Voice: {p.tts_provider_used || 'Tamil TTS'} • Music: {p.music_provider_used || p.music_category} • No app watermark
                      </p>
                    </>
                  )}
                </article>
              ))
            )}
          </div>
        )}
      </main>

      {/* Mobile Bottom Navigation */}
      <nav className="fixed bottom-0 inset-x-0 z-30 pb-safe bg-night-950/90 backdrop-blur-xl border-t border-blue-200/10">
        <div className="max-w-lg mx-auto grid grid-cols-3 h-16">
          {[
            { id: 'create', label: 'Create', Icon: Sparkles },
            { id: 'scenes', label: 'Scenes', Icon: Wand2 },
            { id: 'library', label: 'Reels', Icon: Film },
          ].map(({ id, label, Icon }) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`flex flex-col items-center justify-center gap-1 text-[11px] font-semibold transition ${
                tab === id ? 'text-amber-200' : 'text-slate-400'
              }`}
            >
              <Icon className="w-5 h-5" />
              {label}
            </button>
          ))}
        </div>
      </nav>
    </div>
  );
}
