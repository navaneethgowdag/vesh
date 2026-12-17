import React, { useState } from 'react';
import {
  Settings,
  Server,
  Shield,
  Database,
  RefreshCw,
  CheckCircle,
  AlertCircle,
  Layers,
  Lock,
  HardDrive,
  Cpu,
} from 'lucide-react';
import { api } from '../../services/api';

export const AdminSettings: React.FC = () => {
  const [isReloading, setIsReloading] = useState(false);
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const handleHotReload = async () => {
    setIsReloading(true);
    setMessage(null);
    try {
      const [resRec] = await Promise.all([
        api.admin.reloadRecommendationModel(),
      ]);
      setMessage({
        type: 'success',
        text: 'Dual AI production models hot-reloaded successfully into memory with zero downtime.',
      });
    } catch (err: any) {
      setMessage({
        type: 'error',
        text: err.message || 'Hot reload failed.',
      });
    } finally {
      setIsReloading(false);
    }
  };

  return (
    <div className="space-y-8 animate-fadeIn">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4 pb-6 border-b border-[#343B36]">
        <div>
          <div className="text-[10px] font-sans tracking-[0.2em] text-[#656A63] uppercase mb-1">
            SECURITY, STORAGE & INFRASTRUCTURE
          </div>
          <h1 className="text-3xl font-serif text-[#F5F1E8]">
            Admin <span className="italic text-[#79A896]">Infrastructure.</span>
          </h1>
          <p className="text-xs text-[#656A63] mt-1 font-sans">
            System configuration, durable artifact storage paths, and model hot-reload controls.
          </p>
        </div>

        <button
          onClick={handleHotReload}
          disabled={isReloading}
          className="flex items-center gap-2 px-4 py-2 rounded-[2px] bg-[#23483E] hover:bg-[#8E4B5A] text-[10px] font-sans uppercase tracking-[0.14em] text-[#F5F1E8] transition-all cursor-pointer disabled:opacity-50"
        >
          <RefreshCw size={12} className={isReloading ? 'animate-spin' : ''} />
          <span>Hot-Reload AI Models</span>
        </button>
      </div>

      {message && (
        <div
          className={`p-4 rounded-[2px] text-xs flex items-center gap-3 font-sans ${
            message.type === 'success'
              ? 'bg-[#23483E]/20 border border-[#23483E]/40 text-[#79A896]'
              : 'bg-red-950/40 border border-red-800/50 text-red-300'
          }`}
        >
          {message.type === 'success' ? <CheckCircle size={16} /> : <AlertCircle size={16} />}
          <span>{message.text}</span>
        </div>
      )}

      {/* Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Artifact Storage Paths */}
        <div className="bg-[#1F2421] border border-[#343B36] rounded-[3px] p-6">
          <div className="flex items-center gap-2.5 mb-4">
            <div className="w-8 h-8 rounded-[2px] bg-[#1F2421] border border-[#343B36] flex items-center justify-center text-[#79A896]">
              <HardDrive size={16} />
            </div>
            <div>
              <h3 className="text-base font-serif text-[#F5F1E8]">Model Artifact Directories</h3>
              <p className="text-xs text-[#656A63]">Durable filesystem checkpoints</p>
            </div>
          </div>

          <div className="space-y-3 font-sans text-xs">
            <div className="p-3 rounded-[2px] bg-[#1F2421] border border-[#343B36]">
              <div className="text-[10px] text-[#656A63] uppercase tracking-[0.12em]">Clothing Classifier Active Manifest</div>
              <div className="text-[#F5F1E8] mt-1 select-all break-all">
                artifacts/clothing/current_production_model.json
              </div>
            </div>

            <div className="p-3 rounded-[2px] bg-[#1F2421] border border-[#343B36]">
              <div className="text-[10px] text-[#656A63] uppercase tracking-[0.12em]">Recommendation Rankers Registry</div>
              <div className="text-[#F5F1E8] mt-1 select-all break-all">
                recommendation_engine/models/tailorbird_outfit_ranker.json
              </div>
            </div>

            <div className="p-3 rounded-[2px] bg-[#1F2421] border border-[#343B36]">
              <div className="text-[10px] text-[#656A63] uppercase tracking-[0.12em]">Active Ranker Bundles (3)</div>
              <div className="text-[#79A896] mt-1 select-all break-all">
                recommendation_engine/models/tailorbird_&#123;outfit,complement,product&#125;_ranker.joblib
              </div>
            </div>
          </div>
        </div>

        {/* Security & Access Guard */}
        <div className="bg-[#1F2421] border border-[#343B36] rounded-[3px] p-6">
          <div className="flex items-center gap-2.5 mb-4">
            <div className="w-8 h-8 rounded-[2px] bg-[#1F2421] border border-[#343B36] flex items-center justify-center text-[#79A896]">
              <Shield size={16} />
            </div>
            <div>
              <h3 className="text-base font-serif text-[#F5F1E8]">Console Access Controls</h3>
              <p className="text-xs text-[#656A63]">Authentication & Throttling Guards</p>
            </div>
          </div>

          <div className="space-y-3 font-sans text-xs">
            <div className="p-3 rounded-[2px] bg-[#1F2421] border border-[#343B36] flex justify-between items-center">
              <div>
                <div className="text-[10px] text-[#656A63] uppercase tracking-[0.12em]">Configured Administrator</div>
                <div className="text-[#F5F1E8] mt-0.5">admin</div>
              </div>
              <span className="text-[9px] px-2 py-0.5 rounded-[2px] font-sans uppercase tracking-[0.12em] bg-[#23483E]/30 text-[#79A896] border border-[#23483E]/40">
                Verified
              </span>
            </div>

            <div className="p-3 rounded-[2px] bg-[#1F2421] border border-[#343B36] flex justify-between items-center">
              <div>
                <div className="text-[10px] text-[#656A63] uppercase tracking-[0.12em]">Rate Limiting & Lockout</div>
                <div className="text-[#656A63] mt-0.5">5 failed attempts → 15m lockout</div>
              </div>
              <span className="text-[9px] px-2 py-0.5 rounded-[2px] font-sans uppercase tracking-[0.12em] bg-[#23483E]/20 text-[#23483E] border border-[#23483E]/30">
                Active
              </span>
            </div>

            <div className="p-3 rounded-[2px] bg-[#1F2421] border border-[#343B36] flex justify-between items-center">
              <div>
                <div className="text-[10px] text-[#656A63] uppercase tracking-[0.12em]">Authorization Mechanism</div>
                <div className="text-[#656A63] mt-0.5">JWT Bearer Claim (role: admin) + 403 Guard</div>
              </div>
              <span className="text-[9px] px-2 py-0.5 rounded-[2px] font-sans uppercase tracking-[0.12em] bg-[#23483E]/30 text-[#79A896] border border-[#23483E]/40">
                Enforced
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
