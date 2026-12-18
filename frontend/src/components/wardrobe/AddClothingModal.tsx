import React, { useState, useEffect, useRef } from 'react';
import {
  Upload,
  Camera,
  Shirt,
  Sparkles,
  Check,
  RefreshCw,
  AlertCircle,
  Eye,
  CheckCircle2,
  Loader2,
  Tag,
  Palette,
  ShieldCheck,
  Compass,
  Layers,
  X,
} from 'lucide-react';
import { Modal } from '../ui/Modal';
import { Button } from '../ui/Button';
import { useApp } from '../../context/AppContext';
import { api } from '../../services/api';
import { GarmentReview } from './GarmentReview';
import { useAsyncLock } from '../../hooks/useAsyncLock';
import { generateUploadId } from '../../utils/prepareImageForUpload';

interface AddClothingModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSwitchToBatch?: () => void;
}

type UploadStep = 'idle' | 'analyzing' | 'review' | 'saving' | 'failed';

export const AddClothingModal: React.FC<AddClothingModalProps> = ({
  isOpen,
  onClose,
  onSwitchToBatch,
}) => {
  const { refreshData, showToast } = useApp();
  const { execute: runAnalyze, isLocked: isAnalyzing } = useAsyncLock();
  // Workflow State
  const [step, setStep] = useState<UploadStep>('idle');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [localPreviewUrl, setLocalPreviewUrl] = useState<string | null>(null);
  const [activeItemId, setActiveItemId] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // File input refs
  const fileInputRef = useRef<HTMLInputElement>(null);
  const cameraInputRef = useRef<HTMLInputElement>(null);

  // Reset state when modal is opened or closed
  useEffect(() => {
    if (!isOpen) {
      setStep('idle');
      setSelectedFile(null);
      if (localPreviewUrl) {
        URL.revokeObjectURL(localPreviewUrl);
      }
      setLocalPreviewUrl(null);
      setActiveItemId(null);
      setErrorMessage(null);
    }
  }, [isOpen]);

  const handleFileChosen = async (file: File) => {
    if (!file) return;

    if (!file.type.startsWith('image/')) {
      showToast('Please upload a valid image file (JPEG, PNG, WebP).', 'info');
      return;
    }

    if (file.size > 10 * 1024 * 1024) {
      showToast('Image file size must be 10MB or less.', 'info');
      return;
    }

    await runAnalyze(async () => {
      // Immediate local preview of the original image
      setSelectedFile(file);
      const preview = URL.createObjectURL(file);
      setLocalPreviewUrl(preview);
      setStep('analyzing');
      setErrorMessage(null);

      try {
        // Direct upload: optimizes < 500 KB before single upload and runs AI extraction
        const uploadId = generateUploadId();
        const res = await api.clothing.upload(file, {
          uploadId,
        });

        setActiveItemId(res.itemId);
        if (res.status === 'failed' || res.stage === 'failed') {
          setStep('failed');
          setErrorMessage(res.processingError || 'Photo saved. Retry analysis from your wardrobe.');
          await refreshData(true);
          return;
        }

        setStep('review');
        showToast('AI analysis complete! Review and adjust your garment attributes below.', 'success');
      } catch (err: any) {
        setStep('failed');
        const msg = err.message || 'Failed to analyze clothing photograph.';
        setErrorMessage(msg);
        showToast(msg, 'info');
      }
    });
  };
  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Add to Wardrobe"
      subtitle="Single Photo AI Extraction · TailorBird Vision AI"
      maxWidth="4xl"
    >
      <div className="space-y-6">
        {/* Visual Progress Stepper */}
        <div className="bg-[#EFEAE0] dark:bg-[#262C28] p-3 rounded-[3px] border border-[#DDD8CC] dark:border-[#343B36]">
          <div className="grid grid-cols-3 gap-2 text-center text-xs">
            {/* Step 1: Upload */}
            <div
              className={`flex items-center justify-center gap-1.5 py-1.5 px-2 rounded-[2px] font-medium transition-colors ${
                step === 'idle'
                  ? 'bg-[#232923] text-[#F5F1E8] dark:bg-[#F5F1E8] dark:text-[#232923] font-semibold shadow-xs'
                  : 'text-[#656A63] dark:text-[#79A896]'
              }`}
            >
              {step !== 'idle' ? (
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400 flex-shrink-0" />
              ) : (
                <Upload className="w-3.5 h-3.5 flex-shrink-0" />
              )}
              <span className="truncate uppercase tracking-[0.1em] text-[10px]">1. Select Photo</span>
            </div>

            {/* Step 2: AI Analysis */}
            <div
              className={`flex items-center justify-center gap-1.5 py-1.5 px-2 rounded-[2px] font-medium transition-colors ${
                step === 'analyzing'
                  ? 'bg-[#232923] text-[#F5F1E8] dark:bg-[#F5F1E8] dark:text-[#232923] font-semibold shadow-xs'
                  : step === 'review' || step === 'saving'
                  ? 'text-[#656A63] dark:text-[#79A896]'
                  : 'text-[#656A63]/50 dark:text-[#79A896]/40'
              }`}
            >
              {step === 'analyzing' ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin flex-shrink-0" />
              ) : step === 'review' || step === 'saving' ? (
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400 flex-shrink-0" />
              ) : (
                <Sparkles className="w-3.5 h-3.5 flex-shrink-0" />
              )}
              <span className="truncate uppercase tracking-[0.1em] text-[10px]">2. AI Analysis</span>
            </div>

            {/* Step 3: Review Attributes */}
            <div
              className={`flex items-center justify-center gap-1.5 py-1.5 px-2 rounded-[2px] font-medium transition-colors ${
                step === 'review' || step === 'saving'
                  ? 'bg-[#232923] text-[#F5F1E8] dark:bg-[#F5F1E8] dark:text-[#232923] font-semibold shadow-xs'
                  : 'text-[#656A63]/50 dark:text-[#79A896]/40'
              }`}
            >
              <ShieldCheck className="w-3.5 h-3.5 flex-shrink-0" />
              <span className="truncate uppercase tracking-[0.1em] text-[10px]">3. Review & Save</span>
            </div>
          </div>
        </div>

        {/* ------------------------------------------------------------- */}
        {/* STEP 1: INITIAL PHOTO UPLOAD DROPZONE */}
        {/* ------------------------------------------------------------- */}
        {step === 'idle' && (
          <div className="space-y-4">
            <div
              onClick={() => fileInputRef.current?.click()}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                if (e.dataTransfer.files && e.dataTransfer.files[0]) {
                  handleFileChosen(e.dataTransfer.files[0]);
                }
              }}
              className="border-2 border-dashed border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E] dark:hover:border-[#79A896] rounded-[3px] p-8 sm:p-12 text-center cursor-pointer transition-all bg-[#EFEAE0]/50 dark:bg-[#262C28]/50 hover:bg-[#EFEAE0] dark:hover:bg-[#262C28] group"
            >
              <div className="w-16 h-16 rounded-[2px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] group-hover:scale-105 flex items-center justify-center mx-auto mb-4 text-[#23483E] dark:text-[#79A896] transition-transform">
                <Upload className="w-8 h-8" />
              </div>
              <h3 className="font-serif text-xl sm:text-2xl text-[#232923] dark:text-[#F5F1E8] mb-1">
                Upload clothing photo
              </h3>
              <p className="text-xs sm:text-sm text-[#656A63] dark:text-[#DDD8CC] max-w-sm mx-auto mb-4 font-sans leading-relaxed">
                Drag and drop your garment photo here, or click to browse. Flat-lay, hanger, or worn photos supported.
              </p>

              <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-[2px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] text-[10px] uppercase tracking-[0.08em] font-medium text-[#232923] dark:text-[#F5F1E8]">
                <Sparkles className="w-3.5 h-3.5 text-[#23483E] dark:text-[#79A896]" />
                TailorBird Vision AI extracts 9 fashion attributes directly from photo
              </div>
            </div>

            {/* Camera / Action buttons */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
              <Button
                variant="outline"
                size="md"
                onClick={() => cameraInputRef.current?.click()}
                icon={<Camera className="w-4 h-4" />}
                className="flex-1 sm:flex-initial rounded-[2px] border-[#DDD8CC] dark:border-[#343B36] uppercase tracking-[0.1em] text-xs"
              >
                Take Photo
              </Button>

              {onSwitchToBatch && (
                <button
                  type="button"
                  onClick={onSwitchToBatch}
                  className="text-xs font-semibold uppercase tracking-[0.1em] text-[#23483E] dark:text-[#79A896] hover:underline"
                >
                  Upload multiple items together
                </button>
              )}
            </div>

            {/* Hidden native file pickers */}
            <input
              ref={fileInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp,image/heic,image/avif"
              className="hidden"
              onChange={(e) => {
                if (e.target.files && e.target.files[0]) {
                  handleFileChosen(e.target.files[0]);
                }
              }}
            />
            <input
              ref={cameraInputRef}
              type="file"
              accept="image/*"
              capture="environment"
              className="hidden"
              onChange={(e) => {
                if (e.target.files && e.target.files[0]) {
                  handleFileChosen(e.target.files[0]);
                }
              }}
            />
          </div>
        )}

        {/* ------------------------------------------------------------- */}
        {/* STEP 2: ANALYZING SPINNER */}
        {/* ------------------------------------------------------------- */}
        {step === 'analyzing' && (
          <div className="text-center py-12 px-4 space-y-4">
            <div className="relative w-20 h-20 mx-auto">
              {localPreviewUrl ? (
                <img
                  src={localPreviewUrl}
                  alt="Analyzing preview"
                  className="w-20 h-20 rounded-[3px] object-cover border border-[#DDD8CC] dark:border-[#343B36] opacity-60"
                />
              ) : (
                <div className="w-20 h-20 rounded-[3px] bg-[#EFEAE0] dark:bg-[#262C28] flex items-center justify-center">
                  <Shirt className="w-10 h-10 text-[#656A63]" />
                </div>
              )}
              <div className="absolute inset-0 flex items-center justify-center">
                <Loader2 className="w-8 h-8 text-[#23483E] dark:text-[#79A896] animate-spin" />
              </div>
            </div>

            <div>
              <h3 className="font-serif text-lg text-[#232923] dark:text-[#F5F1E8]">
                Analyzing image...
              </h3>
              <p className="text-xs text-[#656A63] dark:text-[#DDD8CC] mt-1 max-w-sm mx-auto font-sans">
                Running TailorBird Vision AI to extract garment identification, appearance, and catalog context.
              </p>
            </div>
          </div>
        )}

        {/* ------------------------------------------------------------- */}
        {/* STEP FAILED NOTICE */}
        {/* ------------------------------------------------------------- */}
        {step === 'failed' && (
          <div className="p-5 rounded-[3px] bg-rose-50 dark:bg-rose-950/30 border border-rose-200 dark:border-rose-800 text-center space-y-3">
            <div className="w-10 h-10 rounded-[2px] bg-rose-100 dark:bg-rose-900/50 text-rose-600 dark:text-rose-400 flex items-center justify-center mx-auto">
              <AlertCircle className="w-5 h-5" />
            </div>
            <div>
              <h4 className="font-serif text-base text-rose-900 dark:text-rose-200">
                Upload or Analysis Failed
              </h4>
              <p className="text-xs text-rose-700 dark:text-rose-300 mt-0.5">
                {errorMessage || 'An error occurred during processing. Please try again with a clear photo.'}
              </p>
            </div>
            <div className="pt-2 flex justify-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setStep('idle')}
                icon={<RefreshCw className="w-3.5 h-3.5" />}
                className="rounded-[2px] border-[#DDD8CC] uppercase tracking-[0.1em] text-xs"
              >
                Try Another Photo
              </Button>
            </div>
          </div>
        )}

        {step === 'review' && activeItemId && (
          <GarmentReview id={activeItemId} preview={localPreviewUrl} onSaved={onClose} />
        )}
      </div>
    </Modal>
  );
};
