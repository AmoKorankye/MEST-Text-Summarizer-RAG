"use client";

import { useState, useRef, useEffect } from "react";
import Image from "next/image";
import {
  Link,
  FileText,
  Type,
  Loader2,
  Plus,
  X,
  ArrowRight,
  ArrowLeft,
  AlertCircle,
  WifiOff,
} from "lucide-react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { toast } from "sonner";
import {
  summarizeMultiple,
  chatWithDocuments,
  chatWithSystem,
  ChatMessage,
} from "@/lib/api";

const MAX_SOURCES = 5;

type SourceType = "url" | "pdf" | "text";

interface Source {
  id: string;
  type: SourceType;
  value: string;
  file?: File;
  title?: string;
}

type ViewState = "input" | "chat";

export function KwaksSummarizer() {
  const [sources, setSources] = useState<Source[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<ViewState>("input");
  const [summary, setSummary] = useState<string | null>(null);
  const [context, setContext] = useState<string>("");
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([]);
  const [isChatLoading, setIsChatLoading] = useState(false);
  const [mainInput, setMainInput] = useState("");
  const [attachOpen, setAttachOpen] = useState(false);
  const [attachMode, setAttachMode] = useState<SourceType | null>(null);
  const [urlInput, setUrlInput] = useState("");
  const [textInput, setTextInput] = useState("");
  const [textTitleInput, setTextTitleInput] = useState("");

  const fileInputRef = useRef<HTMLInputElement>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);
  const preChatEndRef = useRef<HTMLDivElement>(null);
  const [preChatHistory, setPreChatHistory] = useState<ChatMessage[]>([]);
  const [isPreChatLoading, setIsPreChatLoading] = useState(false);
  const [isIdle, setIsIdle] = useState(false);
  const idleTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const resetTimer = () => {
      setIsIdle(false);
      if (idleTimerRef.current) clearTimeout(idleTimerRef.current);
      idleTimerRef.current = setTimeout(() => setIsIdle(true), 30000);
    };
    resetTimer();
    window.addEventListener("mousemove", resetTimer);
    window.addEventListener("keydown", resetTimer);
    window.addEventListener("click", resetTimer);
    window.addEventListener("touchstart", resetTimer);
    return () => {
      if (idleTimerRef.current) clearTimeout(idleTimerRef.current);
      window.removeEventListener("mousemove", resetTimer);
      window.removeEventListener("keydown", resetTimer);
      window.removeEventListener("click", resetTimer);
      window.removeEventListener("touchstart", resetTimer);
    };
  }, []);

  const addUrlSource = () => {
    if (!urlInput.trim()) return;
    setSources((prev) => {
      if (prev.length >= MAX_SOURCES) {
        toast.warning(`Only ${MAX_SOURCES} sources allowed per summary.`, {
          description: "Remove an existing source to add a new one.",
        });
        return prev;
      }
      const next = [...prev, { id: crypto.randomUUID(), type: "url" as const, value: urlInput.trim() }];
      if (next.length === MAX_SOURCES) {
        toast.info(`You've reached the ${MAX_SOURCES}-source limit.`, {
          description: "Attach button is now disabled.",
        });
      }
      return next;
    });
    setUrlInput("");
    setAttachMode(null);
    setAttachOpen(false);
  };

  const addTextSource = () => {
    if (!textInput.trim()) return;
    setSources((prev) => {
      if (prev.length >= MAX_SOURCES) {
        toast.warning(`Only ${MAX_SOURCES} sources allowed per summary.`, {
          description: "Remove an existing source to add a new one.",
        });
        return prev;
      }
      const next = [
        ...prev,
        {
          id: crypto.randomUUID(),
          type: "text" as const,
          value: textInput.trim(),
          title: textTitleInput.trim() || undefined,
        },
      ];
      if (next.length === MAX_SOURCES) {
        toast.info(`You've reached the ${MAX_SOURCES}-source limit.`, {
          description: "Attach button is now disabled.",
        });
      }
      return next;
    });
    setTextInput("");
    setTextTitleInput("");
    setAttachMode(null);
    setAttachOpen(false);
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files) return;
    setSources((prev) => {
      const pdfs = Array.from(files).filter((f) => f.type === "application/pdf");
      const available = MAX_SOURCES - prev.length;
      if (available <= 0) {
        toast.warning(`Only ${MAX_SOURCES} sources allowed per summary.`);
        return prev;
      }
      const toAdd = pdfs.slice(0, available);
      const skipped = pdfs.length - toAdd.length;
      const next = [
        ...prev,
        ...toAdd.map((file) => ({ id: crypto.randomUUID(), type: "pdf" as const, value: file.name, file })),
      ];
      if (skipped > 0) {
        toast.warning(`${skipped} file${skipped > 1 ? "s" : ""} skipped — ${MAX_SOURCES}-source limit reached.`);
      } else if (next.length === MAX_SOURCES) {
        toast.info(`You've reached the ${MAX_SOURCES}-source limit.`, {
          description: "Attach button is now disabled.",
        });
      }
      return next;
    });
    setAttachOpen(false);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const removeSource = (id: string) => {
    setSources((prev) => prev.filter((s) => s.id !== id));
  };

  const handleSystemMessage = async () => {
    if (!mainInput.trim() || isPreChatLoading) return;
    const userMsg = mainInput.trim();
    setMainInput("");
    setPreChatHistory((prev) => [...prev, { role: "user", content: userMsg }]);
    setIsPreChatLoading(true);
    const result = await chatWithSystem(userMsg, preChatHistory);
    setIsPreChatLoading(false);
    setTimeout(() => preChatEndRef.current?.scrollIntoView({ behavior: "smooth" }), 100);
    if (result.success && result.data) {
      setPreChatHistory((prev) => [...prev, { role: "assistant", content: result.data!.response }]);
      return;
    }
    const errMsg = result.error?.type === "network_error"
      ? "Can't reach the server right now."
      : (result.error?.message ?? "Sorry, something went wrong. Try again!");
    setPreChatHistory((prev) => [...prev, { role: "assistant", content: errMsg, isError: true }]);
  };

  const handleSubmit = async () => {
    if (view === "chat") {
      await handleSendMessage();
      return;
    }

    // No sources — treat as a system/persona question
    if (sources.length === 0) {
      await handleSystemMessage();
      return;
    }

    setIsLoading(true);
    setError(null);

    const result = await summarizeMultiple(sources, mainInput.trim() || undefined);
    setIsLoading(false);
    setMainInput("");

    if (result.success && result.data) {
      setSummary(result.data.summary);
      setContext(result.data.context);
      setChatHistory([{ role: "assistant", content: result.data.summary }]);
      setView("chat");
      return;
    }

    const errType = result.error?.type;
    const errMsg = result.error?.message ?? "Failed to summarize. Please try again.";

    if (errType === "network_error") {
      toast.error("Server unreachable", {
        description: "Make sure the Flask server is running.",
        duration: 6000,
      });
    } else if (errType === "server_error") {
      toast.error("Server error", {
        description: errMsg,
        duration: 6000,
      });
    } else if (errType === "rate_limit") {
      toast.warning("Slow down!", {
        description: errMsg,
        duration: 6000,
      });
    } else {
      // validation_error, file_too_large, parse_error, unknown — show inline
      setError(errMsg);
    }
  };

  const handleSendMessage = async () => {
    if (!mainInput.trim() || isChatLoading) return;

    const userMessage = mainInput.trim();
    setMainInput("");
    setChatHistory((prev) => [...prev, { role: "user", content: userMessage }]);
    setIsChatLoading(true);

    const result = await chatWithDocuments(userMessage, context, chatHistory);
    setIsChatLoading(false);
    setTimeout(() => chatEndRef.current?.scrollIntoView({ behavior: "smooth" }), 100);

    if (result.success && result.data) {
      setChatHistory((prev) => [
        ...prev,
        { role: "assistant", content: result.data!.response },
      ]);
      return;
    }

    const errType = result.error?.type;
    if (errType === "network_error") {
      toast.error("Server unreachable", {
        description: "Check that the Flask server is still running.",
        duration: 6000,
      });
      setChatHistory((prev) => [
        ...prev,
        { role: "assistant", content: "Connection lost — make sure the server is running.", isError: true },
      ]);
    } else {
      setChatHistory((prev) => [
        ...prev,
        {
          role: "assistant",
          content: result.error?.message ?? "Sorry, I had trouble answering that. Please try again.",
          isError: true,
        },
      ]);
    }
  };

  const handleReset = () => {
    setSources([]);
    setSummary(null);
    setContext("");
    setChatHistory([]);
    setPreChatHistory([]);
    setView("input");
    setError(null);
    setMainInput("");
  };

  const getSourceIcon = (type: SourceType) => {
    switch (type) {
      case "url":
        return <Link className="h-3 w-3" />;
      case "pdf":
        return <FileText className="h-3 w-3" />;
      case "text":
        return <Type className="h-3 w-3" />;
    }
  };

  const getSourceLabel = (source: Source) => {
    if (source.type === "url") {
      try {
        return new URL(source.value).hostname;
      } catch {
        return source.value.slice(0, 20);
      }
    }
    if (source.type === "text") return source.title || "Text";
    return source.value;
  };

  // Chat View
  if (view === "chat") {
    return (
      <div className="w-full max-w-lg mx-auto flex flex-col h-[600px]">
        {/* Chat Header */}
        <div className="flex items-center gap-3 mb-4">
          <Button variant="ghost" size="icon" className="h-8 w-8" onClick={handleReset}>
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <Image
            src={isChatLoading ? "/working.webp" : "/sticker.webp"}
            alt="Kwaku"
            width={40}
            height={40}
            className="rounded-full"
          />
          <div>
            <p className="font-semibold text-sm">Kwaku</p>
            <p className="text-xs text-muted-foreground">
              {isChatLoading
                ? "thinking..."
                : `${sources.length} source${sources.length !== 1 ? "s" : ""} loaded`}
            </p>
          </div>
        </div>

        {/* Chat Messages */}
        <div className="flex-1 overflow-y-auto space-y-3 mb-4 p-3 bg-muted/20 rounded-xl">
          {chatHistory.map((msg, i) => (
            <div
              key={i}
              className={`p-3 rounded-2xl text-sm max-w-[85%] ${
                msg.role === "user"
                  ? "bg-primary text-primary-foreground ml-auto"
                  : msg.isError
                  ? "bg-destructive/10 border border-destructive/20 text-destructive"
                  : "bg-muted"
              }`}
            >
              {msg.isError && (
                <span className="inline-flex items-center gap-1 mb-1 font-medium text-xs">
                  <AlertCircle className="h-3 w-3" />
                  Error
                </span>
              )}
              <p className={msg.isError ? "text-xs" : ""}>{msg.content}</p>
            </div>
          ))}
          {isChatLoading && (
            <div className="bg-muted p-3 rounded-2xl w-fit">
              <Loader2 className="h-4 w-4 animate-spin" />
            </div>
          )}
          <div ref={chatEndRef} />
        </div>

        {/* Chat Input */}
        <div className="flex items-end gap-2">
          <Textarea
            placeholder="Ask about your documents..."
            value={mainInput}
            onChange={(e) => setMainInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSendMessage();
              }
            }}
            disabled={isChatLoading}
            rows={1}
            className="flex-1 rounded-2xl px-4 py-2.5 min-h-[42px] max-h-48 overflow-y-auto"
          />
          <Button
            onClick={handleSendMessage}
            disabled={!mainInput.trim() || isChatLoading}
            size="icon"
            className="h-10 w-10 rounded-full shrink-0"
          >
            {isChatLoading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <ArrowRight className="h-4 w-4" />
            )}
          </Button>
        </div>
      </div>
    );
  }

  // Input View (Landing)
  return (
    <div className="w-full max-w-lg mx-auto flex flex-col items-center">
      {/* Sticker */}
      <Image
        src={isLoading ? "/working.webp" : isIdle ? "/tired.webp" : "/sticker.webp"}
        alt="Kwaks"
        width={180}
        height={180}
        className="mb-6"
        priority
      />

      {/* Heading */}
      <h1 className={`font-bold mb-2 text-center ${isIdle && !isLoading ? "text-2xl" : "text-4xl"}`}>
        {isLoading ? "on it, give me a sec..." : isIdle ? "bro hurry up and let\u2019s summarise something" : "meet Kwaku"}
      </h1>
      <p className="text-muted-foreground mb-6">what do you have for me today?</p>

      {/* Pre-upload system chat */}
      {preChatHistory.length > 0 && (
        <div className="w-full max-h-52 overflow-y-auto space-y-2 mb-4 p-3 bg-muted/20 rounded-xl">
          {preChatHistory.map((msg, i) => (
            <div
              key={i}
              className={`p-2.5 rounded-2xl text-sm max-w-[85%] ${
                msg.role === "user"
                  ? "bg-primary text-primary-foreground ml-auto"
                  : msg.isError
                  ? "bg-destructive/10 border border-destructive/20 text-destructive"
                  : "bg-muted"
              }`}
            >
              {msg.isError && (
                <span className="inline-flex items-center gap-1 mb-0.5 font-medium text-xs">
                  <AlertCircle className="h-3 w-3" />
                  Error
                </span>
              )}
              <p className={msg.isError ? "text-xs" : ""}>{msg.content}</p>
            </div>
          ))}
          {isPreChatLoading && (
            <div className="bg-muted p-2.5 rounded-2xl w-fit">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            </div>
          )}
          <div ref={preChatEndRef} />
        </div>
      )}

      {/* Attached Sources */}
      {sources.length > 0 && (
        <div className="flex flex-wrap gap-2 mb-4 justify-center">
          {sources.map((source) => (
            <div
              key={source.id}
              className="flex items-center gap-1.5 px-3 py-1.5 bg-muted rounded-full text-sm"
            >
              {getSourceIcon(source.type)}
              <span className="max-w-[120px] truncate">{getSourceLabel(source)}</span>
              <button
                onClick={() => removeSource(source.id)}
                className="text-muted-foreground hover:text-destructive ml-1"
              >
                <X className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="w-full flex items-start gap-2.5 p-3 mb-4 bg-destructive/10 border border-destructive/20 rounded-xl text-sm text-destructive">
          {error.toLowerCase().includes("connect") || error.toLowerCase().includes("reach") ? (
            <WifiOff className="h-4 w-4 mt-0.5 shrink-0" />
          ) : (
            <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
          )}
          <span className="flex-1">{error}</span>
          <button
            onClick={() => setError(null)}
            className="shrink-0 opacity-60 hover:opacity-100 transition-opacity"
            aria-label="Dismiss error"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Input Row */}
      <div className="w-full flex items-end gap-2">
        {/* Attach Button */}
        <Popover open={attachOpen} onOpenChange={(open) => {
          if (open && sources.length >= MAX_SOURCES) {
            toast.warning(`Only ${MAX_SOURCES} sources allowed per summary.`, {
              description: "Remove an existing source to add a new one.",
            });
            return;
          }
          setAttachOpen(open);
          if (!open) setAttachMode(null);
        }}>
          <PopoverTrigger asChild>
            <Button
              variant="outline"
              size="icon"
              className="h-12 w-12 rounded-full shrink-0"
              disabled={sources.length >= MAX_SOURCES}
              aria-label={sources.length >= MAX_SOURCES ? "Max sources reached" : "Add source"}
            >
              <Plus className="h-5 w-5" />
            </Button>
          </PopoverTrigger>
          <PopoverContent className="w-64 p-2" align="start">
            {!attachMode && (
              <div className="space-y-1">
                <button
                  onClick={() => setAttachMode("url")}
                  className="w-full flex items-center gap-3 p-2.5 rounded-lg hover:bg-muted text-sm"
                >
                  <Link className="h-4 w-4" />
                  Paste a link
                </button>
                <button
                  onClick={() => fileInputRef.current?.click()}
                  className="w-full flex items-center gap-3 p-2.5 rounded-lg hover:bg-muted text-sm"
                >
                  <FileText className="h-4 w-4" />
                  Upload PDF
                </button>
                <button
                  onClick={() => setAttachMode("text")}
                  className="w-full flex items-center gap-3 p-2.5 rounded-lg hover:bg-muted text-sm"
                >
                  <Type className="h-4 w-4" />
                  Paste text
                </button>
              </div>
            )}

            {attachMode === "url" && (
              <div className="space-y-2">
                <div className="flex items-center gap-2 text-sm font-medium">
                  <button onClick={() => setAttachMode(null)} className="text-muted-foreground hover:text-foreground">
                    <ArrowLeft className="h-4 w-4" />
                  </button>
                  Paste a link
                </div>
                <Input
                  type="url"
                  placeholder="https://example.com/article"
                  value={urlInput}
                  onChange={(e) => setUrlInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && addUrlSource()}
                  autoFocus
                />
                <Button size="sm" onClick={addUrlSource} disabled={!urlInput.trim()} className="w-full">
                  Add Link
                </Button>
              </div>
            )}

            {attachMode === "text" && (
              <div className="space-y-2">
                <div className="flex items-center gap-2 text-sm font-medium">
                  <button onClick={() => setAttachMode(null)} className="text-muted-foreground hover:text-foreground">
                    <ArrowLeft className="h-4 w-4" />
                  </button>
                  Paste text
                </div>
                <Input
                  type="text"
                  placeholder="Title (optional)"
                  value={textTitleInput}
                  onChange={(e) => setTextTitleInput(e.target.value)}
                />
                <Textarea
                  placeholder="Paste your text here..."
                  value={textInput}
                  onChange={(e) => setTextInput(e.target.value)}
                  rows={4}
                  className="resize-none"
                  autoFocus
                />
                <Button size="sm" onClick={addTextSource} disabled={!textInput.trim()} className="w-full">
                  Add Text
                </Button>
              </div>
            )}
          </PopoverContent>
        </Popover>

        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf"
          multiple
          onChange={handleFileSelect}
          className="hidden"
        />

        {/* Main Input */}
        <Textarea
          placeholder={sources.length === 0 ? "Ask me anything…" : "Focus on… (optional)"}
          value={mainInput}
          onChange={(e) => setMainInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleSubmit();
            }
          }}
          disabled={isLoading || isPreChatLoading}
          rows={1}
          className="flex-1 rounded-2xl px-5 py-3 min-h-[48px] max-h-48 overflow-y-auto"
        />

        {/* Submit Button */}
        <Button
          onClick={handleSubmit}
          disabled={(sources.length === 0 && !mainInput.trim()) || isLoading || isPreChatLoading}
          size="icon"
          className="h-12 w-12 rounded-full shrink-0"
        >
          {isLoading ? (
            <Loader2 className="h-5 w-5 animate-spin" />
          ) : (
            <ArrowRight className="h-5 w-5" />
          )}
        </Button>
      </div>

      {/* Source limit disclaimer */}
      <p className="text-xs text-muted-foreground mt-3 text-center">
        {sources.length >= MAX_SOURCES
          ? `⚠️ Max ${MAX_SOURCES} sources reached — remove one to add another.`
          : `Up to ${MAX_SOURCES} sources can be summarized at once.`}
      </p>
    </div>
  );
}

export default KwaksSummarizer;
