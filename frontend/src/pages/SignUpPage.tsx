import { SignUp } from "@clerk/react";
import { ShieldCheck } from "lucide-react";

export default function SignUpPage() {
  return <div className="relative flex min-h-svh items-center justify-center overflow-hidden bg-[#0B1120] p-4"><div className="absolute inset-0 bg-[radial-gradient(circle_at_70%_20%,rgba(59,130,246,0.14),transparent_32%)]" /><div className="relative z-10 flex w-full max-w-[460px] flex-col items-center gap-6 rounded-2xl border border-white/10 bg-[#111827]/85 p-5 shadow-2xl shadow-black/40 backdrop-blur-xl sm:p-9"><div className="flex items-center gap-3"><span className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-500/15 text-blue-400 ring-1 ring-blue-400/30"><ShieldCheck className="h-5 w-5" /></span><span className="text-base font-semibold text-white" data-testid="signup-brand-name">ViolenceWatch AI</span></div><SignUp routing="path" path="/sign-up" signInUrl="/sign-in" /></div></div>;
}