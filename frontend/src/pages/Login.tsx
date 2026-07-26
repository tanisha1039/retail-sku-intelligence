import React, { useState } from 'react';
import { Layers, Shield, Lock, User, Sparkles } from 'lucide-react';

interface LoginProps {
  onLoginSuccess: () => void;
}

export const Login: React.FC<LoginProps> = ({ onLoginSuccess }) => {
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('password');
  const [isLoading, setIsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    setErrorMsg('');

    // Mock validation
    setTimeout(() => {
      if (username === 'admin' && password === 'password') {
        onLoginSuccess();
      } else {
        setErrorMsg('Invalid username or password. Use admin / password');
        setIsLoading(false);
      }
    }, 800);
  };

  return (
    <div className="flex h-screen w-screen items-center justify-center bg-[#070b19] overflow-hidden relative">
      {/* Decorative Blur Orbs */}
      <div className="absolute top-1/4 left-1/4 h-[300px] w-[300px] rounded-full bg-indigo-500/10 blur-[100px] animate-pulse-slow" />
      <div className="absolute bottom-1/4 right-1/4 h-[300px] w-[300px] rounded-full bg-cyan-500/10 blur-[100px] animate-pulse-slow" />

      {/* Login Card Container */}
      <div className="glass-panel w-full max-w-md p-8 rounded-3xl shadow-premium z-10 space-y-6">
        <div className="flex flex-col items-center text-center gap-2">
          <div className="h-12 w-12 bg-indigo-500/20 border border-indigo-500/30 rounded-2xl flex items-center justify-center text-indigo-400">
            <Layers className="h-7 w-7" />
          </div>
          <h1 className="text-xl font-bold bg-gradient-to-r from-indigo-300 via-slate-200 to-cyan-300 bg-clip-text text-transparent mt-2">
            Retail SKU Intelligence Platform
          </h1>
          <p className="text-xs text-slate-500 font-semibold uppercase tracking-wider mt-1">
            Enterprise Decision Dashboard
          </p>
        </div>

        {errorMsg && (
          <div className="bg-red-500/10 border border-red-500/20 rounded-xl px-4 py-3 text-xs text-red-400 flex items-center gap-2">
            <Shield className="h-4 w-4" />
            <span>{errorMsg}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1">
            <label className="text-[10px] text-slate-400 font-bold uppercase tracking-wide">Username</label>
            <div className="relative">
              <User className="absolute left-3.5 top-3.5 h-4 w-4 text-slate-500" />
              <input
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full pl-10 pr-4 py-3 text-xs rounded-xl glass-input"
                placeholder="Enter username"
              />
            </div>
          </div>

          <div className="space-y-1">
            <label className="text-[10px] text-slate-400 font-bold uppercase tracking-wide">Password</label>
            <div className="relative">
              <Lock className="absolute left-3.5 top-3.5 h-4 w-4 text-slate-500" />
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full pl-10 pr-4 py-3 text-xs rounded-xl glass-input"
                placeholder="Enter password"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={isLoading}
            className="w-full py-3 bg-gradient-to-r from-indigo-600 to-indigo-500 hover:from-indigo-500 hover:to-indigo-400 disabled:opacity-50 text-slate-100 font-bold text-xs rounded-xl transition-all shadow-lg shadow-indigo-600/20 cursor-pointer flex items-center justify-center gap-2 mt-6"
          >
            {isLoading ? 'Authenticating...' : 'Sign In to Dashboard'}
          </button>
        </form>

        <div className="pt-2 text-center text-[10px] text-slate-500 border-t border-slate-800/80">
          <span className="flex items-center justify-center gap-1">
            <Sparkles className="h-3 w-3 text-indigo-400" />
            AI-driven stockout & profit optimization models
          </span>
        </div>
      </div>
    </div>
  );
};
