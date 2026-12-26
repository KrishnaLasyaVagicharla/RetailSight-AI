import { useCallback, useEffect, useRef, useState } from 'react';
import { sanitizeAssistantMessage } from '../components/MarkdownRenderer';

/**
 * Convert a sanitized Markdown assistant reply into readable plain text for clipboard copy.
 * Preserves headings, lists, and tables while stripping internal provider metadata.
 */
export function formatAssistantTextForCopy(raw: string): string {
  const clean = sanitizeAssistantMessage(raw);
  if (!clean) return '';

  const lines = clean.split('\n');
  const out: string[] = [];

  for (const line of lines) {
    const trimmed = line.trim();
    // Skip pure markdown table separator rows like | --- | :---: | --- |
    if (/^\|[\s:|-]+\|$/.test(trimmed)) continue;

    // Convert table rows into clean tab/spaced columns
    if (trimmed.startsWith('|') && trimmed.endsWith('|')) {
      const cells = trimmed
        .slice(1, -1)
        .split('|')
        .map((c) => c.trim().replace(/\*\*|__|`/g, ''));
      out.push(cells.join('\t'));
      continue;
    }

    // Remove markdown heading hashes
    let text = line.replace(/^#{1,6}\s+/, '');
    // Convert markdown links [label](url) -> label (url)
    text = text.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '$1 ($2)');
    // Remove inline formatting markers (** __ * _ `)
    text = text
      .replace(/\*\*([^*]+)\*\*/g, '$1')
      .replace(/__([^_]+)__/g, '$1')
      .replace(/`([^`]+)`/g, '$1')
      .replace(/(?<!\*)\*([^*\n]+)\*(?!\*)/g, '$1')
      .replace(/(?<!_)_([^_\n]+)_(?!_)/g, '$1');
    // Normalize bullet list markers
    text = text.replace(/^(\s*)[*-]\s+/, '$1• ');
    out.push(text);
  }

  return out.join('\n').replace(/\n{3,}/g, '\n\n').trim();
}

export async function copyToClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fall through to legacy execCommand copy
  }
  try {
    const el = document.createElement('textarea');
    el.value = text;
    el.setAttribute('readonly', '');
    el.style.position = 'fixed';
    el.style.left = '-9999px';
    document.body.appendChild(el);
    el.select();
    const ok = document.execCommand('copy');
    document.body.removeChild(el);
    return ok;
  } catch {
    return false;
  }
}

export function getSpeechLangCode(language: string): string {
  if (language === 'te') return 'te-IN';
  if (language === 'hi') return 'hi-IN';
  return 'en-IN';
}

export function getSpeechLanguageName(language: string): string {
  if (language === 'te') return 'Telugu';
  if (language === 'hi') return 'Hindi';
  return 'English';
}

/**
 * Match a browser SpeechSynthesis voice strictly to the selected language.
 * Never silently falls back from Telugu or Hindi to an unrelated language voice.
 */
export function findMatchingVoice(
  langCode: string,
  voices: SpeechSynthesisVoice[],
): SpeechSynthesisVoice | null {
  if (!voices || voices.length === 0) return null;
  const target = langCode.toLowerCase();
  const prefix = target.split('-')[0];

  // Exact locale match (e.g., te-IN, hi-IN, en-IN)
  const exact = voices.find((v) => (v.lang || '').toLowerCase().replace('_', '-') === target);
  if (exact) return exact;

  // Same language family match (e.g., te, hi, en-US/en-GB)
  const family = voices.find((v) => (v.lang || '').toLowerCase().startsWith(`${prefix}-`) || (v.lang || '').toLowerCase() === prefix);
  if (family) return family;

  return null;
}

export function useSpeechSynthesis(language: string, isActive = true) {
  const [speakingId, setSpeakingId] = useState<number | null>(null);
  const [voiceNotice, setVoiceNotice] = useState<string>('');
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const currentUtteranceRef = useRef<SpeechSynthesisUtterance | null>(null);

  const stopSpeaking = useCallback(() => {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    currentUtteranceRef.current = null;
    setSpeakingId(null);
  }, []);

  // Load installed browser voices and subscribe to voiceschanged
  useEffect(() => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    const synth = window.speechSynthesis;
    const updateVoices = () => {
      try {
        setVoices(synth.getVoices ? synth.getVoices() : []);
      } catch {
        setVoices([]);
      }
    };
    updateVoices();
    if (typeof synth.addEventListener === 'function') {
      synth.addEventListener('voiceschanged', updateVoices);
      return () => synth.removeEventListener('voiceschanged', updateVoices);
    }
    const prev = synth.onvoiceschanged;
    synth.onvoiceschanged = updateVoices;
    return () => {
      synth.onvoiceschanged = prev;
    };
  }, []);

  // Stop speech whenever language changes
  useEffect(() => {
    stopSpeaking();
    setVoiceNotice('');
  }, [language, stopSpeaking]);

  // Stop speech when drawer closes or page unmounts
  useEffect(() => {
    if (!isActive) stopSpeaking();
  }, [isActive, stopSpeaking]);

  useEffect(() => {
    return () => {
      stopSpeaking();
    };
  }, [stopSpeaking]);

  const toggleSpeak = useCallback(
    (msgId: number, rawText: string) => {
      if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
        setVoiceNotice('Text-to-speech is not supported in this browser.');
        return;
      }

      // Clicking Stop Speaking while this message is playing
      if (speakingId === msgId) {
        stopSpeaking();
        return;
      }

      // Stop any previously playing speech before starting a new message
      stopSpeaking();
      setVoiceNotice('');

      const synth = window.speechSynthesis;
      const langCode = getSpeechLangCode(language);
      const langName = getSpeechLanguageName(language);
      const availableVoices = synth.getVoices ? synth.getVoices() : voices;
      const matchedVoice = findMatchingVoice(langCode, availableVoices);

      // Strictly block silent fallback to an unrelated language for Telugu / Hindi
      if (!matchedVoice && (language === 'te' || language === 'hi' || availableVoices.length > 0)) {
        setVoiceNotice(
          `A ${langName} (${langCode}) speech voice is not available on this device or browser. ` +
          `Install a ${langName} voice in your OS/browser settings or switch to a language with an installed voice.`
        );
        return;
      }

      const plainText = formatAssistantTextForCopy(rawText);
      if (!plainText) return;

      const utt = new SpeechSynthesisUtterance(plainText);
      utt.lang = matchedVoice?.lang || langCode;
      if (matchedVoice) {
        utt.voice = matchedVoice;
      }
      utt.onend = () => {
        if (currentUtteranceRef.current === utt) {
          currentUtteranceRef.current = null;
          setSpeakingId(null);
        }
      };
      utt.onerror = () => {
        if (currentUtteranceRef.current === utt) {
          currentUtteranceRef.current = null;
          setSpeakingId(null);
        }
      };

      currentUtteranceRef.current = utt;
      setSpeakingId(msgId);
      synth.speak(utt);
    },
    [language, speakingId, stopSpeaking, voices],
  );

  return {
    speakingId,
    voiceNotice,
    clearVoiceNotice: () => setVoiceNotice(''),
    toggleSpeak,
    stopSpeaking,
  };
}
