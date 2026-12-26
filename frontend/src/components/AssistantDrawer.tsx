import React, { useEffect, useRef, useState } from 'react';
import {
  Bot,
  Check,
  Copy,
  ImagePlus,
  Mic,
  MicOff,
  Pencil,
  RotateCcw,
  Send,
  Square,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  Volume2,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import { useLanguage } from '../context/LanguageContext';
import type { ShelfInspection } from '../types';
import { Badge, Button, Modal, Notice } from './UI';
import { MarkdownRenderer, filterVisibleSources } from './MarkdownRenderer';
import { copyToClipboard, formatAssistantTextForCopy, useSpeechSynthesis } from '../utils/assistantUtils';

const SUGGESTED_QUESTIONS: Record<string, string[]> = {
  en: [
    'Which products need restocking?',
    'Give me a list of urgent inventory issues.',
    'Are there any empty shelf spaces?',
    'Show me products approaching expiry.',
    'Are there any price mismatches?',
    'Summarize the latest shelf condition.',
  ],
  te: [
    'ఏ ఉత్పత్తులకు రీస్టాకింగ్ అవసరం?',
    'అత్యవసర ఇన్వెంటరీ సమస్యలను చూపించండి.',
    'ఖాళీ షెల్ఫ్ స్థలాలు ఉన్నాయా?',
    'గడువు దగ్గరలో ఉన్న ఉత్పత్తులు ఏవి?',
  ],
  hi: [
    'किन उत्पादों को रीस्टॉकिंग की आवश्यकता है?',
    'तुरंत ध्यान देने वाले इन्वेंटरी मुद्दे दिखाएँ।',
    'क्या कोई खाली शेल्फ स्थान हैं?',
    'समाप्ति के करीब वाले उत्पाद दिखाएँ।',
  ],
};

interface ChatMsg {
  id: number;
  role: 'user' | 'assistant';
  message: string;
  image_path?: string | null;
  sources?: { type: string; label: string }[];
  mode?: string;
  feedback?: 'up' | 'down' | null;
  created_at?: string;
}

interface AssistantDrawerProps {
  open: boolean;
  onClose: () => void;
}

export const AssistantDrawer: React.FC<AssistantDrawerProps> = ({ open, onClose }) => {
  const { language: globalLang, setLanguage: setGlobalLang, t } = useLanguage();
  const [status, setStatus] = useState<any>(null);
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [inspections, setInspections] = useState<ShelfInspection[]>([]);
  const [sessionId, setSessionId] = useState<string>(() => `sess_${Math.random().toString(36).slice(2, 10)}`);
  const [input, setInput] = useState('');
  const [chatLang, setChatLang] = useState<string>(globalLang);
  const [inspectionId, setInspectionId] = useState<string>('');
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [imagePreview, setImagePreview] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [listening, setListening] = useState(false);
  const [loadedOnce, setLoadedOnce] = useState(false);
  const [error, setError] = useState('');

  // Copy, Edit, Delete state
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editDraft, setEditDraft] = useState('');
  const [savingEdit, setSavingEdit] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<ChatMsg | null>(null);
  const [deleting, setDeleting] = useState(false);

  const endRef = useRef<HTMLDivElement | null>(null);

  const { speakingId, voiceNotice, clearVoiceNotice, toggleSpeak, stopSpeaking } = useSpeechSynthesis(chatLang, open);

  // Sync assistant language with header language selector
  useEffect(() => {
    setChatLang(globalLang);
  }, [globalLang]);

  useEffect(() => {
    if (!open || loadedOnce) return;
    setLoadedOnce(true);
    Promise.all([
      api.get('/api/assistant/status'),
      api.get<ShelfInspection[]>('/api/monitoring/inspections?limit=20'),
      api.get<ChatMsg[]>('/api/assistant/history'),
    ])
      .then(([st, ins, hist]) => {
        setStatus(st);
        setInspections(ins);
        if (Array.isArray(hist) && hist.length > 0) {
          const lastSess = (hist[hist.length - 1] as any).session_id;
          const sessMsgs = hist.filter((m: any) => m.session_id === lastSess);
          setSessionId(lastSess);
          setMessages(sessMsgs);
        }
      })
      .catch((e) => setError(e.message));
  }, [open, loadedOnce]);

  useEffect(() => {
    if (open && editingId === null) {
      endRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages, sending, open, editingId]);

  // Close drawer with Escape key
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !deleteTarget) {
        stopSpeaking();
        onClose();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose, deleteTarget, stopSpeaking]);

  const handleClose = () => {
    stopSpeaking();
    setEditingId(null);
    onClose();
  };

  const startNewChat = () => {
    stopSpeaking();
    setSessionId(`sess_${Math.random().toString(36).slice(2, 10)}`);
    setMessages([]);
    setEditingId(null);
    setError('');
  };

  const sendMessage = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text || sending) return;
    setError('');
    setSending(true);
    const tempId = -Date.now();
    const optimistic: ChatMsg = {
      id: tempId,
      role: 'user',
      message: text,
      image_path: imagePreview,
    };
    setMessages((prev) => [...prev, optimistic]);
    setInput('');
    const currentFile = imageFile;
    setImageFile(null);
    setImagePreview(null);

    try {
      const form = new FormData();
      form.append('message', text);
      form.append('session_id', sessionId);
      form.append('language', chatLang);
      if (inspectionId) form.append('inspection_id', inspectionId);
      if (currentFile) form.append('image', currentFile);

      const res = await api.post('/api/assistant/chat', form);
      setSessionId(res.session_id);
      setMessages((prev) => [
        ...prev.map((m) =>
          m.id === tempId && res.user_message_id
            ? { ...m, id: res.user_message_id, image_path: res.user_image_url || m.image_path }
            : m
        ),
        res.assistant_message,
      ]);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSending(false);
    }
  };

  const handleCopy = async (msg: ChatMsg) => {
    const plain = formatAssistantTextForCopy(msg.message);
    const ok = await copyToClipboard(plain);
    if (ok) {
      setCopiedId(msg.id);
      window.setTimeout(() => setCopiedId((prev) => (prev === msg.id ? null : prev)), 2000);
    } else {
      setError('Unable to copy text in this browser.');
    }
  };

  const handleFeedback = async (msg: ChatMsg, rating: 'up' | 'down') => {
    if (msg.id < 0) return;
    const nextRating = msg.feedback === rating ? null : rating;
    const prevRating = msg.feedback ?? null;
    setMessages((prev) => prev.map((m) => (m.id === msg.id ? { ...m, feedback: nextRating } : m)));
    try {
      await api.put(`/api/assistant/messages/${msg.id}/feedback`, { rating: nextRating });
    } catch (err: any) {
      setMessages((prev) => prev.map((m) => (m.id === msg.id ? { ...m, feedback: prevRating } : m)));
      setError(err.message);
    }
  };

  const startEdit = (msg: ChatMsg) => {
    stopSpeaking();
    setEditingId(msg.id);
    setEditDraft(msg.message);
    setError('');
  };

  const saveEdit = async (msg: ChatMsg) => {
    const trimmed = editDraft.trim();
    if (!trimmed || savingEdit || msg.id < 0) return;
    setSavingEdit(true);
    setError('');
    try {
      const res = await api.put(`/api/assistant/messages/${msg.id}/edit`, {
        message: trimmed,
        language: chatLang,
      });
      const removed = new Set<number>(res.removed_message_ids || []);
      setMessages((prev) => {
        const updated = prev
          .filter((m) => !removed.has(m.id))
          .map((m) => (m.id === msg.id ? { ...m, message: res.edited_message.message } : m));
        return [...updated, res.assistant_message];
      });
      setEditingId(null);
      setEditDraft('');
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSavingEdit(false);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget || deleting) return;
    if (deleteTarget.id < 0) {
      setMessages((prev) => prev.filter((m) => m.id !== deleteTarget.id));
      setDeleteTarget(null);
      return;
    }
    setDeleting(true);
    setError('');
    stopSpeaking();
    try {
      const res = await api.del<{ deleted_ids: number[] }>(`/api/assistant/messages/${deleteTarget.id}`);
      const removed = new Set<number>(res?.deleted_ids || [deleteTarget.id]);
      setMessages((prev) => prev.filter((m) => !removed.has(m.id)));
      setDeleteTarget(null);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setDeleting(false);
    }
  };

  const toggleVoice = () => {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) {
      setError('Speech recognition is not supported in this browser. Try Chrome or Edge.');
      return;
    }
    const recognition = new SR();
    recognition.lang = chatLang === 'hi' ? 'hi-IN' : chatLang === 'te' ? 'te-IN' : 'en-IN';
    recognition.interimResults = false;
    setListening(true);
    recognition.onresult = (e: any) => {
      const transcript = e.results[0][0].transcript;
      setInput((prev) => (prev ? `${prev} ${transcript}` : transcript));
      setListening(false);
    };
    recognition.onerror = () => setListening(false);
    recognition.onend = () => setListening(false);
    recognition.start();
  };

  const suggestions = SUGGESTED_QUESTIONS[chatLang] || SUGGESTED_QUESTIONS.en;

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end pointer-events-none">
      {/* Subtle backdrop — keeps app visible on desktop */}
      <div
        className="fixed inset-0 bg-slate-900/30 dark:bg-black/50 pointer-events-auto lg:bg-slate-900/15 transition-opacity"
        onClick={handleClose}
        aria-hidden="true"
      />

      {/* Slide-in Right Panel */}
      <aside
        role="dialog"
        aria-label={t('asst.title')}
        className="relative z-10 pointer-events-auto w-full sm:w-[420px] md:w-[460px] h-full bg-white dark:bg-[#1d1230] border-l border-[#E6D9F2] dark:border-[#3d2862] shadow-2xl flex flex-col"
      >
        {/* Header */}
        <div className="px-4 py-3.5 border-b border-white/15 flex items-center justify-between gap-2 bg-[#4B286D] text-white">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-lg bg-[#9B72CF]/25 border border-[#E6D9F2]/30 flex items-center justify-center text-[#E6D9F2] shrink-0">
              <Bot className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h2 className="text-sm font-semibold truncate">{t('asst.title')}</h2>
              <p className="text-[11px] text-[#E6D9F2]/80 truncate">{t('asst.subtitle')}</p>
            </div>
          </div>
          <div className="flex items-center gap-1 shrink-0">
            <button
              type="button"
              onClick={startNewChat}
              title={t('common.newChat')}
              className="p-1.5 rounded-lg text-slate-300 hover:text-white hover:bg-white/10 transition-colors cursor-pointer"
            >
              <RotateCcw className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={handleClose}
              title={t('common.close')}
              aria-label={t('common.close')}
              className="p-1.5 rounded-lg text-slate-300 hover:text-white hover:bg-white/10 transition-colors cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Context Bar */}
        <div className="px-4 py-2.5 border-b border-slate-200 dark:border-[#253d57] bg-slate-50 flex items-center gap-2">
          <select
            value={chatLang}
            onChange={(e) => {
              const val = e.target.value as 'en' | 'te' | 'hi';
              setChatLang(val);
              setGlobalLang(val);
            }}
            aria-label={t('header.languageTip')}
            className="px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
          >
            <option value="en">English</option>
            <option value="te">తెలుగు (Telugu)</option>
            <option value="hi">हिन्दी (Hindi)</option>
          </select>
          <select
            value={inspectionId}
            onChange={(e) => setInspectionId(e.target.value)}
            className="flex-1 min-w-0 px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg bg-white truncate"
          >
            <option value="">{t('asst.allStores')}</option>
            {inspections.map((i) => (
              <option key={i.id} value={String(i.id)}>
                #{i.id} {i.shelf_name}
              </option>
            ))}
          </select>
        </div>

        {/* Status / Errors / Voice Notice */}
        <div className="px-4 pt-3 empty:hidden space-y-2">
          {status?.active_provider === 'local' && (
            <Notice variant="warning">
              <strong>{status.mode_label}</strong>
            </Notice>
          )}
          {voiceNotice && (
            <Notice variant="warning">
              <div className="flex items-start justify-between gap-2">
                <span>{voiceNotice}</span>
                <button type="button" onClick={clearVoiceNotice} className="shrink-0 opacity-70 hover:opacity-100 cursor-pointer" aria-label={t('common.close')}>
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            </Notice>
          )}
          {error && <Notice variant="error">{error}</Notice>}
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-4 py-4 space-y-3">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center py-6">
              <div className="w-12 h-12 rounded-2xl bg-[#F3EDF8] text-[#7851A9] flex items-center justify-center mb-3">
                <Bot className="w-6 h-6" />
              </div>
              <h3 className="text-sm font-semibold text-[#4B286D]">{t('asst.emptyTitle')}</h3>
              <p className="text-xs text-slate-500 max-w-xs mt-1 mb-4">{t('asst.emptyDesc')}</p>
              <div className="flex flex-wrap justify-center gap-1.5">
                {suggestions.map((q) => (
                  <button
                    key={q}
                    onClick={() => sendMessage(q)}
                    className="px-3 py-1.5 text-xs rounded-full border border-[#E6D9F2] bg-white hover:border-[#9B72CF] hover:bg-[#F3EDF8] text-slate-700 transition-colors cursor-pointer"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => {
              const visibleSources = m.role === 'assistant' ? filterVisibleSources(m.sources) : [];
              const isSpeaking = speakingId === m.id;
              const isCopied = copiedId === m.id;
              const isEditing = editingId === m.id;
              const canMutate = m.id > 0;
              return (
                <div key={m.id} className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
                  <div
                    className={`max-w-[92%] min-w-0 rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed ${
                      m.role === 'user'
                        ? 'bg-[#7851A9] text-white'
                        : 'bg-[#F3EDF8] text-slate-800 border border-[#E6D9F2]'
                    }`}
                  >
                    {m.image_path && (
                      <img src={m.image_path} alt="Query attachment" className="w-40 h-28 object-cover rounded-lg mb-2 border border-white/20" />
                    )}
                    {m.role === 'assistant' ? (
                      <MarkdownRenderer content={m.message} className="text-xs" />
                    ) : isEditing ? (
                      <div className="space-y-2 min-w-[210px] sm:min-w-[260px]">
                        <textarea
                          value={editDraft}
                          onChange={(e) => setEditDraft(e.target.value)}
                          rows={3}
                          placeholder={t('asst.editPlaceholder')}
                          className="w-full px-2.5 py-1.5 text-xs rounded-lg bg-white text-slate-900 border border-[#E6D9F2] focus:outline-none"
                        />
                        <div className="flex justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => { setEditingId(null); setEditDraft(''); }}
                            disabled={savingEdit}
                            className="px-2.5 py-1 rounded-md bg-white/15 hover:bg-white/25 text-white text-[11px] font-medium cursor-pointer"
                          >
                            {t('common.cancel')}
                          </button>
                          <button
                            type="button"
                            onClick={() => saveEdit(m)}
                            disabled={savingEdit || !editDraft.trim()}
                            className="px-2.5 py-1 rounded-md bg-white text-[#4B286D] hover:bg-[#F3EDF8] text-[11px] font-semibold disabled:opacity-50 cursor-pointer"
                          >
                            {savingEdit ? t('asst.savingEdit') : t('common.save')}
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="whitespace-pre-wrap break-words">{m.message}</div>
                    )}

                    {m.role === 'assistant' && (
                      <div className="mt-2.5 pt-2 border-t border-[#E6D9F2]/90 space-y-1.5 text-[10px] text-slate-500">
                        {visibleSources.length > 0 && (
                          <div className="flex flex-wrap gap-1">
                            {visibleSources.map((s, idx) => (
                              <Badge key={idx} variant="purple">{s.label}</Badge>
                            ))}
                          </div>
                        )}
                        <div className="flex flex-wrap items-center justify-between gap-1.5">
                          <div className="flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => handleFeedback(m, 'up')}
                              disabled={!canMutate}
                              title={t('common.like')}
                              aria-label={t('common.like')}
                              aria-pressed={m.feedback === 'up'}
                              className={`p-1 rounded transition-colors cursor-pointer disabled:opacity-40 ${
                                m.feedback === 'up'
                                  ? 'bg-[#7851A9] text-white'
                                  : 'hover:bg-[#E6D9F2] hover:text-[#4B286D]'
                              }`}
                            >
                              <ThumbsUp className="w-3 h-3" />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleFeedback(m, 'down')}
                              disabled={!canMutate}
                              title={t('common.dislike')}
                              aria-label={t('common.dislike')}
                              aria-pressed={m.feedback === 'down'}
                              className={`p-1 rounded transition-colors cursor-pointer disabled:opacity-40 ${
                                m.feedback === 'down'
                                  ? 'bg-rose-600 text-white'
                                  : 'hover:bg-[#E6D9F2] hover:text-rose-600'
                              }`}
                            >
                              <ThumbsDown className="w-3 h-3" />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleCopy(m)}
                              title={isCopied ? t('common.copied') : t('common.copy')}
                              aria-label={isCopied ? t('common.copied') : t('common.copy')}
                              className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded hover:bg-[#E6D9F2] hover:text-[#4B286D] transition-colors cursor-pointer"
                            >
                              {isCopied ? <Check className="w-3 h-3 text-emerald-600" /> : <Copy className="w-3 h-3" />}
                              <span>{isCopied ? t('common.copied') : t('common.copy')}</span>
                            </button>
                          </div>

                          <div className="flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => toggleSpeak(m.id, m.message)}
                              className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded transition-colors cursor-pointer ${
                                isSpeaking
                                  ? 'bg-[#7851A9] text-white'
                                  : 'hover:bg-[#E6D9F2] hover:text-[#4B286D]'
                              }`}
                              title={isSpeaking ? t('common.stopSpeaking') : t('common.speak')}
                              aria-label={isSpeaking ? t('common.stopSpeaking') : t('common.speak')}
                            >
                              {isSpeaking ? <Square className="w-3 h-3 fill-current" /> : <Volume2 className="w-3 h-3" />}
                              <span>{isSpeaking ? t('common.stopSpeaking') : t('common.speak')}</span>
                            </button>
                            {canMutate && (
                              <button
                                type="button"
                                onClick={() => setDeleteTarget(m)}
                                title={t('common.delete')}
                                aria-label={t('common.delete')}
                                className="p-1 rounded hover:bg-rose-100 hover:text-rose-600 transition-colors cursor-pointer"
                              >
                                <Trash2 className="w-3 h-3" />
                              </button>
                            )}
                          </div>
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Subtle User Message Edit / Delete Controls */}
                  {m.role === 'user' && !isEditing && canMutate && (
                    <div className="flex items-center gap-1 mt-1 pr-1 text-[10px] text-slate-400">
                      <button
                        type="button"
                        onClick={() => startEdit(m)}
                        title={t('common.edit')}
                        aria-label={t('common.edit')}
                        className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded hover:bg-[#F3EDF8] hover:text-[#4B286D] transition-colors cursor-pointer"
                      >
                        <Pencil className="w-3 h-3" /> {t('common.edit')}
                      </button>
                      <button
                        type="button"
                        onClick={() => setDeleteTarget(m)}
                        title={t('common.delete')}
                        aria-label={t('common.delete')}
                        className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded hover:bg-rose-50 hover:text-rose-600 transition-colors cursor-pointer"
                      >
                        <Trash2 className="w-3 h-3" /> {t('common.delete')}
                      </button>
                    </div>
                  )}
                </div>
              );
            })
          )}
          {sending && (
            <div className="flex justify-start">
              <div className="bg-slate-100 text-slate-500 rounded-2xl px-3.5 py-2 text-xs">{t('asst.thinking')}</div>
            </div>
          )}
          <div ref={endRef} />
        </div>

        {/* Composer */}
        <div className="p-3 border-t border-slate-200 bg-white">
          {imagePreview && (
            <div className="mb-2 inline-flex items-center gap-2 bg-slate-100 rounded-lg p-1.5">
              <img src={imagePreview} alt="" className="w-10 h-8 object-cover rounded" />
              <span className="text-[11px] text-slate-600 truncate max-w-[180px]">{imageFile?.name}</span>
              <button type="button" onClick={() => { setImageFile(null); setImagePreview(null); }} className="p-0.5 hover:bg-slate-200 rounded cursor-pointer">
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
          <div className="flex items-center gap-1.5">
            <label className="p-2 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-600 cursor-pointer shrink-0" title="Attach image">
              <ImagePlus className="w-4 h-4" />
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (!f) return;
                  setImageFile(f);
                  setImagePreview(URL.createObjectURL(f));
                }}
              />
            </label>
            <button
              type="button"
              onClick={toggleVoice}
              className={`p-2 rounded-lg border cursor-pointer shrink-0 ${
                listening ? 'bg-rose-50 border-rose-300 text-rose-600' : 'border-slate-200 hover:bg-slate-50 text-slate-600'
              }`}
              title="Voice input"
            >
              {listening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
            </button>
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && sendMessage()}
              placeholder={t('asst.placeholder')}
              className="flex-1 min-w-0 px-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#9B72CF]"
            />
            <Button onClick={() => sendMessage()} loading={sending} disabled={!input.trim()} size="sm" className="shrink-0">
              <Send className="w-3.5 h-3.5" />
            </Button>
          </div>
        </div>
      </aside>

      {/* Delete Confirmation Modal */}
      <Modal
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title={t('asst.deleteTitle')}
        maxWidth="max-w-sm"
      >
        <div className="space-y-4 pointer-events-auto">
          <p className="text-xs text-slate-600 leading-relaxed">
            {deleteTarget?.role === 'user' ? t('asst.deleteConfirmUser') : t('asst.deleteConfirmAsst')}
          </p>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" size="sm" onClick={() => setDeleteTarget(null)} disabled={deleting}>
              {t('common.cancel')}
            </Button>
            <Button type="button" variant="danger" size="sm" loading={deleting} onClick={confirmDelete}>
              <Trash2 className="w-3.5 h-3.5" /> {t('common.delete')}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
};
