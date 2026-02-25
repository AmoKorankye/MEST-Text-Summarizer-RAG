import Image from "next/image";
import { KwaksSummarizer } from "@/components/kwaks-summarizer";
import { ThemeToggle } from "@/components/theme-toggle";

export default function Page() {
  return (
    <div className="min-h-screen">
      {/* Top bar */}
      <div className="fixed top-0 left-0 right-0 z-50 flex items-center justify-between px-4 py-3">
        {/* Badge */}
        <div className="flex items-center gap-1.5 bg-muted/80 backdrop-blur-sm border border-border/40 rounded-full px-3 py-1.5 text-xs text-muted-foreground">
          <Image
            src="/icon.webp"
            alt="Kwaks icon"
            width={16}
            height={16}
            className="rounded-full"
          />
          <span>kwaks - your AI text summariser</span>
        </div>

        {/* Dark mode toggle */}
        <ThemeToggle />
      </div>

      {/* Main content */}
      <main className="min-h-screen flex items-center justify-center p-4 pt-16 bg-gradient-to-b from-background to-muted/30">
        <KwaksSummarizer />
      </main>
    </div>
  );
}
