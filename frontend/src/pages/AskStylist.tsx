import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Send, RotateCcw } from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { EditorialPageHeader } from '../components/editorial/EditorialPageHeader';
import { Button } from '../components/ui/Button';
import { AtelierSpinner } from '../components/ui/LuxuryPageLoader';
import { useApp } from '../context/AppContext';
import { api } from '../services/api';
import { AskTailorBirdResponse } from '../types';
import { cn } from '../utils/cn';

interface ChatMessage {
  id: string;
  sender: 'user' | 'stylist';
  text: string;
  structured_reply?: {
    summary: string;
    recommendations: string[];
    wardrobe_pairings: string[];
  } | null;
  suggested_pairings?: string[];
  suggested_followups?: string[];
}

const STARTER_PROMPTS = [
  'What should I wear to work?',
  'How can I style this shirt?',
  'What goes with these pants?',
  'What is missing from my wardrobe?',
];

export const AskStylist: React.FC = () => {
  const { wardrobe, showToast } = useApp();
  const [searchParams, setSearchParams] = useSearchParams();

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [asking, setAsking] = useState(false);

  const scrollContainerRef = useRef<HTMLDivElement | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const shouldAutoScrollRef = useRef(true);
  const initialPromptHandledRef = useRef(false);

  const handleScroll = () => {
    const el = scrollContainerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    shouldAutoScrollRef.current = distanceFromBottom < 120;
  };

  useEffect(() => {
    if (shouldAutoScrollRef.current) {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages, asking]);

  const sendMessage = useCallback(
    async (rawText?: string) => {
      const text = (rawText ?? input).trim();
      if (!text || asking) return;

      shouldAutoScrollRef.current = true;
      setMessages((prev) => [
        ...prev,
        { id: `user_${Date.now()}`, sender: 'user', text },
      ]);
      if (!rawText) setInput('');
      setAsking(true);

      try {
        const res: AskTailorBirdResponse = await api.wardrobeGap.askTailorBird(text);
        setMessages((prev) => [
          ...prev,
          {
            id: `stylist_${Date.now()}`,
            sender: 'stylist',
            text: res.answer,
            structured_reply: res.structured_reply || null,
            suggested_pairings: res.suggested_pairings,
            suggested_followups: res.suggested_followups,
          },
        ]);
      } catch {
        showToast('Could not reach your stylist assistant.', 'error');
        setMessages((prev) => [
          ...prev,
          {
            id: `err_${Date.now()}`,
            sender: 'stylist',
            text: 'I had trouble checking your wardrobe right now. Please try again in a moment.',
          },
        ]);
      } finally {
        setAsking(false);
      }
    },
    [input, asking, showToast]
  );

  useEffect(() => {
    const promptParam = searchParams.get('prompt');
    if (promptParam && !initialPromptHandledRef.current) {
      initialPromptHandledRef.current = true;
      setSearchParams({}, { replace: true });
      sendMessage(promptParam);
    }
  }, [searchParams, setSearchParams, sendMessage]);

  const handleReset = () => {
    setMessages([]);
    setInput('');
  };

  return (
    <AppShell>
      <div className="flex flex-col h-[calc(100vh-8.5rem)] lg:h-[calc(100vh-4rem)] max-w-4xl mx-auto">
        <div className="pb-4 border-b border-[#DDD8CC] dark:border-[#343B36] flex items-end justify-between gap-4 shrink-0">
          <EditorialPageHeader
            title="Ask"
            italicTitle="Stylist"
            description={`${wardrobe.length} pieces in your wardrobe`}
          />
          {messages.length > 0 && (
            <Button
              variant="outline"
              size="sm"
              onClick={handleReset}
              icon={<RotateCcw className="w-3.5 h-3.5" />}
            >
              New Chat
            </Button>
          )}
        </div>

        {/* Conversation Area */}
        <div
          ref={scrollContainerRef}
          onScroll={handleScroll}
          className="flex-1 overflow-y-auto py-6 space-y-5 pr-1"
        >
          {messages.length === 0 ? (
            <div className="h-full flex flex-col justify-center items-start max-w-xl py-8 space-y-6">
              <div className="space-y-2">
                <h2 className="text-2xl sm:text-3xl font-sans font-semibold text-[#232923] dark:text-[#F5F1E8] tracking-tight">
                  What are we wearing today?
                </h2>
                <p className="text-sm sm:text-base text-[#656A63] dark:text-[#A3ABA5]">
                  Ask about your wardrobe, outfit combinations or styling advice.
                </p>
              </div>

              <div className="flex flex-wrap gap-2.5">
                {STARTER_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    disabled={asking}
                    onClick={() => sendMessage(prompt)}
                    className="px-4 py-2.5 min-h-[42px] rounded-[3px] bg-[#EBD386]/35 dark:bg-[#1F2421] hover:bg-[#EBD386]/65 dark:hover:bg-[#23483E]/60 text-[#232923] dark:text-[#F5F1E8] border border-[#DDD8CC] dark:border-[#343B36] text-sm font-medium transition-colors cursor-pointer text-left"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => {
              const isUser = msg.sender === 'user';
              return (
                <div
                  key={msg.id}
                  className={cn(
                    'flex flex-col animate-fade-in',
                    isUser ? 'items-end' : 'items-start'
                  )}
                >
                  <div
                    className={cn(
                      'max-w-[90%] sm:max-w-[78%] rounded-[4px] px-4 py-3.5 text-sm leading-relaxed font-sans',
                      isUser
                        ? 'bg-[#23483E] text-[#F5F1E8]'
                        : 'bg-[#DCE7E2]/55 dark:bg-[#1F2421] text-[#232923] dark:text-[#F5F1E8] border border-[#C6D5CD] dark:border-[#343B36]'
                    )}
                  >
                    {msg.structured_reply ? (
                      <div className="space-y-3">
                        <p>{msg.structured_reply.summary}</p>
                        {msg.structured_reply.recommendations.length > 0 && (
                          <div className="space-y-1.5">
                            <p className="text-xs font-semibold text-[#23483E] dark:text-[#79A896]">
                              Recommendations
                            </p>
                            <ul className="list-disc list-inside space-y-1">
                              {msg.structured_reply.recommendations.map((rec, idx) => (
                                <li key={idx}>{rec}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                        {msg.structured_reply.wardrobe_pairings.length > 0 && (
                          <div className="space-y-1.5">
                            <p className="text-xs font-semibold text-[#23483E] dark:text-[#79A896]">
                              Pairings
                            </p>
                            <ul className="list-disc list-inside space-y-1">
                              {msg.structured_reply.wardrobe_pairings.map((pair, idx) => (
                                <li key={idx}>{pair}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>
                    ) : (
                      <p className="whitespace-pre-wrap">{msg.text}</p>
                    )}

                    {msg.suggested_pairings && msg.suggested_pairings.length > 0 && (
                      <div className="mt-3 pt-2.5 border-t border-[#DDD8CC]/70 dark:border-[#343B36] flex flex-wrap gap-1.5">
                        {msg.suggested_pairings.map((pair, idx) => (
                          <span
                            key={idx}
                            className="text-xs px-2.5 py-1 rounded-[2px] bg-[#F5F1E8] dark:bg-[#171A18] border border-[#DDD8CC] dark:border-[#343B36]"
                          >
                            {pair}
                          </span>
                        ))}
                      </div>
                    )}

                    {msg.suggested_followups && msg.suggested_followups.length > 0 && (
                      <div className="mt-3 pt-2.5 border-t border-[#DDD8CC]/70 dark:border-[#343B36] flex flex-wrap gap-2">
                        {msg.suggested_followups.map((followup, idx) => (
                          <button
                            key={idx}
                            type="button"
                            disabled={asking}
                            onClick={() => sendMessage(followup)}
                            className="text-xs font-medium px-3 py-1.5 rounded-[3px] bg-[#F5F1E8] dark:bg-[#171A18] text-[#23483E] dark:text-[#79A896] border border-[#23483E]/30 hover:bg-[#DCE7E2] dark:hover:bg-[#23483E]/30 transition-colors cursor-pointer"
                          >
                            {followup}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              );
            })
          )}

          {asking && (
            <div className="flex items-start animate-fade-in">
              <div className="px-4 py-3 rounded-[4px] bg-[#EFEAE0] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] flex items-center gap-2.5">
                <AtelierSpinner size="xs" />
                <span className="text-sm text-[#656A63] dark:text-[#A3ABA5]">
                  Checking your wardrobe...
                </span>
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {/* Sticky Composer */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage();
          }}
          className="pt-3 pb-2 border-t border-[#DDD8CC] dark:border-[#343B36] bg-[#F5F1E8] dark:bg-[#171A18] flex items-center gap-2.5 shrink-0"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about outfits, pairings, or missing pieces..."
            disabled={asking}
            className="flex-1 px-4 py-3 min-h-[46px] rounded-[3px] bg-white dark:bg-[#1F2421] text-sm text-[#232923] dark:text-[#F5F1E8] border border-[#DDD8CC] dark:border-[#343B36] focus:outline-none focus:border-[#23483E]"
          />
          <Button
            type="submit"
            disabled={asking || !input.trim()}
            className="min-h-[46px] px-5 shrink-0"
            aria-label="Send message"
            icon={<Send className="w-4 h-4" />}
          >
            Send
          </Button>
        </form>
      </div>
    </AppShell>
  );
};
