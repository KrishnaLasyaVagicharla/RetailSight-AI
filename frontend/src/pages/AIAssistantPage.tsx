import React, { useEffect, useRef, useState } from 'react';
import {
  Check,
  Copy,
  ImagePlus,
  Mic,
  MicOff,
  Pencil,
  RotateCcw,
  Send,
  Sparkles,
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
import { Badge, Button, Card, Modal, Notice, PageHeader } from '../components/UI';
import { MarkdownRenderer, filterVisibleSources } from '../components/MarkdownRenderer';
import { copyToClipboard, formatAssistantTextForCopy, useSpeechSynthesis } from '../utils/assistantUtils';

const SUGGESTED_QUESTIONS = [
  'Which products need restocking?',
  'Give me a list of urgent inventory issues.',
  'Are there any empty shelf spaces?',
  'Show me products approaching expiry.',
  'Are there any price mismatches?',
  'Summarize the latest shelf condition.',
];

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

export const AIAssistantPage: React.FC = () => {
  const { language: globalLang, setLanguage: setGlobalLang, t } = useLanguage();
  const [status, setStatus] = useState<any>(null);
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [inspections, setInspections] = useState<ShelfInspection[]>([]);
  const [sessionId, setSessionId] = useState<string>(() => `sess_${Math.random().toString(36).slice(2, 10)}`);
  const [input, setInput] = useState('');
  const [language, setLanguage] = useState<string>(globalLang);
  const [inspectionId, setInspectionId] = useState<string>('');
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [imagePreview, setImagePreview] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [listening, setListening] = useState(false);
  const [error, setError] = useState('');

  // Copy, Edit, Delete state
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editDraft, setEditDraft] = useState('');
  const [savingEdit, setSavingEdit] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<ChatMsg | null>(null);
  const [deleting, setDeleting] = useState(false);

  const endRef = useRef<HTMLDivElement | null>(null);

  const { speakingId, voiceNotice, clearVoiceNotice, toggleSpeak, stopSpeaking } = useSpeechSynthesis(language, true);

  useEffect(() => {
    setLanguage(globalLang);
  }, [globalLang]);

  useEffect(() => {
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
  }, []);

  const startNewChat = () => {
    stopSpeaking();
    setSessionId(`sess_${Math.random().toString(36).slice(2, 10)}`);
    setMessages([]);
    setEditingId(null);
    setError('');
  };

  useEffect(() => {
    if (editingId === null) {
      endRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages, sending, editingId]);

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
      form.append('language', language);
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
        language,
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
    recognition.lang = language === 'hi' ? 'hi-IN' : language === 'te' ? 'te-IN' : 'en-IN';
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

  return (
    <div className="flex flex-col h-[calc(100vh-120px)] min-h-[580px]">
      <PageHeader
        title={t('asst.title')}
        subtitle={t('asst.subtitle')}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={language}
              onChange={(e) => {
                const v = e.target.value as 'en' | 'te' | 'hi';
                setLanguage(v);
                setGlobalLang(v);
              }}
              aria-label={t('header.languageTip')}
              className="px-3 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
            >
              <option value="en">English</option>
              <option value="te">Telugu (తెలుగు)</option>
              <option value="hi">Hindi (हिन्दी)</option>
            </select>
            <select value={inspectionId} onChange={(e) => setInspectionId(e.target.value)} className="px-3 py-1.5 text-xs border border-slate-300 rounded-lg bg-white max-w-[200px]">
              <option value="">All Store Context</option>
              {inspections.map((i) => <option key={i.id} value={String(i.id)}>#{i.id} {i.shelf_name}</option>)}
            </select>
            <Button variant="secondary" size="sm" onClick={startNewChat} title={t('common.newChat')}>
              <RotateCcw className="w-3.5 h-3.5" /> {t('common.newChat')}
            </Button>
          </div>
        }
      />

      {status?.active_provider === 'local' && (
        <Notice variant="warning" className="mb-3">
          <strong>{status.mode_label}</strong> {status.setup_hint ? `— ${status.setup_hint}` : ''}
        </Notice>
      )}
      {voiceNotice && (
        <Notice variant="warning" className="mb-3">
          <div className="flex items-start justify-between gap-2">
            <span>{voiceNotice}</span>
            <button type="button" onClick={clearVoiceNotice} className="shrink-0 opacity-70 hover:opacity-100 cursor-pointer" aria-label={t('common.close')}>
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        </Notice>
      )}
      {error && <Notice variant="error" className="mb-3">{error}</Notice>}

      <Card className="flex-1 flex flex-col overflow-hidden">
        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center py-8">
              <div className="w-12 h-12 rounded-2xl bg-[#F3EDF8] text-[#7851A9] flex items-center justify-center mb-3">
                <Sparkles className="w-6 h-6" />
              </div>
              <h3 className="text-base font-semibold text-[#4B286D]">{t('asst.emptyTitle')}</h3>
              <p className="text-xs text-slate-500 max-w-md mt-1 mb-5">{t('asst.emptyDesc')}</p>
              <div className="flex flex-wrap justify-center gap-2 max-w-xl">
                {SUGGESTED_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    onClick={() => sendMessage(q)}
                    className="px-3 py-2 text-xs rounded-full border border-[#E6D9F2] bg-white hover:border-[#9B72CF] hover:bg-[#F3EDF8] text-slate-700 transition-colors cursor-pointer"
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
                  <div className={`max-w-[88%] min-w-0 rounded-2xl px-4 py-3 text-sm ${m.role === 'user' ? 'bg-[#7851A9] text-white' : 'bg-[#F3EDF8] text-slate-800 border border-[#E6D9F2]'}`}>
                    {m.image_path && (
                      <img src={m.image_path} alt="Query attachment" className="w-48 h-32 object-cover rounded-lg mb-2 border border-white/20" />
                    )}
                    {m.role === 'assistant' ? (
                      <MarkdownRenderer content={m.message} className="text-[13px]" />
                    ) : isEditing ? (
                      <div className="space-y-2 min-w-[240px] sm:min-w-[360px]">
                        <textarea
                          value={editDraft}
                          onChange={(e) => setEditDraft(e.target.value)}
                          rows={3}
                          placeholder={t('asst.editPlaceholder')}
                          className="w-full px-3 py-2 text-xs rounded-lg bg-white text-slate-900 border border-[#E6D9F2] focus:outline-none"
                        />
                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => { setEditingId(null); setEditDraft(''); }}
                            disabled={savingEdit}
                            className="px-3 py-1 rounded-md bg-white/15 hover:bg-white/25 text-white text-xs font-medium cursor-pointer"
                          >
                            {t('common.cancel')}
                          </button>
                          <button
                            type="button"
                            onClick={() => saveEdit(m)}
                            disabled={savingEdit || !editDraft.trim()}
                            className="px-3 py-1 rounded-md bg-white text-[#4B286D] hover:bg-[#F3EDF8] text-xs font-semibold disabled:opacity-50 cursor-pointer"
                          >
                            {savingEdit ? t('asst.savingEdit') : t('common.save')}
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="whitespace-pre-wrap break-words leading-relaxed text-[13px]">{m.message}</div>
                    )}

                    {m.role === 'assistant' && (
                      <div className="mt-2.5 pt-2 border-t border-[#E6D9F2]/90 space-y-2 text-[11px] text-slate-500">
                        {visibleSources.length > 0 && (
                          <div className="flex flex-wrap gap-1.5">
                            {visibleSources.map((s, idx) => <Badge key={idx} variant="purple">{s.label}</Badge>)}
                          </div>
                        )}
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => handleFeedback(m, 'up')}
                              disabled={!canMutate}
                              title={t('common.like')}
                              aria-label={t('common.like')}
                              aria-pressed={m.feedback === 'up'}
                              className={`p-1.5 rounded-md transition-colors cursor-pointer disabled:opacity-40 ${
                                m.feedback === 'up'
                                  ? 'bg-[#7851A9] text-white'
                                  : 'hover:bg-[#E6D9F2] hover:text-[#4B286D]'
                              }`}
                            >
                              <ThumbsUp className="w-3.5 h-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleFeedback(m, 'down')}
                              disabled={!canMutate}
                              title={t('common.dislike')}
                              aria-label={t('common.dislike')}
                              aria-pressed={m.feedback === 'down'}
                              className={`p-1.5 rounded-md transition-colors cursor-pointer disabled:opacity-40 ${
                                m.feedback === 'down'
                                  ? 'bg-rose-600 text-white'
                                  : 'hover:bg-[#E6D9F2] hover:text-rose-600'
                              }`}
                            >
                              <ThumbsDown className="w-3.5 h-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleCopy(m)}
                              title={isCopied ? t('common.copied') : t('common.copy')}
                              aria-label={isCopied ? t('common.copied') : t('common.copy')}
                              className="inline-flex items-center gap-1 px-2 py-1 rounded-md hover:bg-[#E6D9F2] hover:text-[#4B286D] transition-colors cursor-pointer"
                            >
                              {isCopied ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                              <span>{isCopied ? t('common.copied') : t('common.copy')}</span>
                            </button>
                          </div>

                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => toggleSpeak(m.id, m.message)}
                              className={`inline-flex items-center gap-1 px-2 py-1 rounded-md transition-colors cursor-pointer ${
                                isSpeaking
                                  ? 'bg-[#7851A9] text-white'
                                  : 'hover:bg-[#E6D9F2] hover:text-[#4B286D]'
                              }`}
                              title={isSpeaking ? t('common.stopSpeaking') : t('common.speak')}
                              aria-label={isSpeaking ? t('common.stopSpeaking') : t('common.speak')}
                            >
                              {isSpeaking ? <Square className="w-3.5 h-3.5 fill-current" /> : <Volume2 className="w-3.5 h-3.5" />}
                              <span>{isSpeaking ? t('common.stopSpeaking') : t('common.speak')}</span>
                            </button>
                            {canMutate && (
                              <button
                                type="button"
                                onClick={() => setDeleteTarget(m)}
                                title={t('common.delete')}
                                aria-label={t('common.delete')}
                                className="p-1.5 rounded-md hover:bg-rose-100 hover:text-rose-600 transition-colors cursor-pointer"
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                              </button>
                            )}
                          </div>
                        </div>
                      </div>
                    )}
                  </div>

                  {m.role === 'user' && !isEditing && canMutate && (
                    <div className="flex items-center gap-1.5 mt-1 pr-1 text-[11px] text-slate-400">
                      <button
                        type="button"
                        onClick={() => startEdit(m)}
                        title={t('common.edit')}
                        aria-label={t('common.edit')}
                        className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded hover:bg-[#F3EDF8] hover:text-[#4B286D] transition-colors cursor-pointer"
                      >
                        <Pencil className="w-3 h-3" /> {t('common.edit')}
                      </button>
                      <button
                        type="button"
                        onClick={() => setDeleteTarget(m)}
                        title={t('common.delete')}
                        aria-label={t('common.delete')}
                        className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded hover:bg-rose-50 hover:text-rose-600 transition-colors cursor-pointer"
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
              <div className="bg-slate-100 text-slate-500 rounded-2xl px-4 py-2.5 text-xs">{t('asst.thinking')}</div>
            </div>
          )}
          <div ref={endRef} />
        </div>

        {/* Composer */}
        <div className="p-4 border-t border-slate-200 bg-white">
          {imagePreview && (
            <div className="mb-2 inline-flex items-center gap-2 bg-slate-100 rounded-lg p-1.5">
              <img src={imagePreview} alt="" className="w-12 h-10 object-cover rounded" />
              <span className="text-xs text-slate-600">{imageFile?.name}</span>
              <button onClick={() => { setImageFile(null); setImagePreview(null); }} className="p-0.5 hover:bg-slate-200 rounded"><X className="w-3.5 h-3.5" /></button>
            </div>
          )}
          <div className="flex items-center gap-2">
            <label className="p-2.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-600 cursor-pointer" title="Attach image">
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
              className={`p-2.5 rounded-lg border cursor-pointer ${listening ? 'bg-rose-50 border-rose-300 text-rose-600' : 'border-slate-200 hover:bg-slate-50 text-slate-600'}`}
              title="Voice input"
            >
              {listening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
            </button>
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && sendMessage()}
              placeholder={`Ask a question in ${language === 'hi' ? 'Hindi' : language === 'te' ? 'Telugu' : 'English'}...`}
              className="flex-1 px-3.5 py-2.5 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#9B72CF]"
            />
            <Button onClick={() => sendMessage()} loading={sending} disabled={!input.trim()}>
              <Send className="w-4 h-4" />
            </Button>
          </div>
        </div>
      </Card>

      {/* Delete Confirmation Modal */}
      <Modal
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title={t('asst.deleteTitle')}
        maxWidth="max-w-sm"
      >
        <div className="space-y-4">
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
