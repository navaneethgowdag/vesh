import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  Upload,
  X,
  Plus,
  Loader2,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  Layers,
  ArrowRight,
  Sparkles,
} from 'lucide-react';
import { Button } from '../ui/Button';
import { useApp } from '../../context/AppContext';
import { api } from '../../services/api';
import { optimizeImage, formatBytes } from '../../utils/imageOptimizer';
import { prepareImageForUpload, generateUploadId } from '../../utils/prepareImageForUpload';
import { useAsyncLock } from '../../hooks/useAsyncLock';
import { CANONICAL_OCCASION_GROUPS } from '../../constants/occasions';
import { BATCH_STARTED_EVENT, BATCH_CLEARED_EVENT } from './BatchProgressDock';

interface BatchUploadModalProps {
  isOpen: boolean;
  onClose: () => void;
  onCompleted?: () => void;
}

interface LocalFilePreview {
  file: File;
  optimizedFile?: File;
  uploadId: string;
  previewUrl: string;
  name: string;
  sizeFormatted: string;
  isOptimizing?: boolean;
  optimizedSizeFormatted?: string;
  savedPercent?: number;
}

interface BatchItemProgress {
  clothing_id: string;
  name: string;
  sequence_order: number;
  status: string;
  stage: string;
  review_required: boolean;
  original_image_url: string;
  error?: string | null;
  duration_seconds: number;
}

const STAGE_LABELS: Record<string, string> = {
  queued: 'In Queue',
  claimed_by_worker: 'Worker Claimed',
  analyzing_clothing: 'Extracting Attributes',
  predictions_ready: 'Attributes Ready',
  ready_for_review: 'Ready for Review',
  completed: 'Completed',
  failed: 'Failed',
  cancelled: 'Cancelled',
};

const ACTIVE_BATCH_KEY = 'tailorbird_active_batch_id';

export const BatchUploadModal: React.FC<BatchUploadModalProps> = ({
  isOpen,
  onClose,
  onCompleted,
}) => {
  const { refreshData, refreshWardrobe, showToast } = useApp();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [selectedFiles, setSelectedFiles] = useState<LocalFilePreview[]>([]);
  const [defaultCategory, setDefaultCategory] = useState<string>('Tops');
  const [defaultOccasion, setDefaultOccasion] = useState<string>('');
  const [wardrobeGroup, setWardrobeGroup] = useState<'daily_work' | 'luxury_special'>('daily_work');

  const [batchId, setBatchId] = useState<string | null>(() => {
    try {
      return sessionStorage.getItem(ACTIVE_BATCH_KEY);
    } catch {
      return null;
    }
  });

  const [isUploading, setIsUploading] = useState(false);
  const [batchStatus, setBatchStatus] = useState<string>('idle'); // idle, uploading, queued, processing, completed, partially_completed, failed
  const [totalItems, setTotalItems] = useState(0);
  const [completedItems, setCompletedItems] = useState(0);
  const [failedItems, setFailedItems] = useState(0);
  const [progressPercentage, setProgressPercentage] = useState(0);
  const [currentProcessingItem, setCurrentProcessingItem] = useState<{
    clothing_id: string;
    name: string;
    sequence_order: number;
    stage: string;
  } | null>(null);
  const [items, setItems] = useState<BatchItemProgress[]>([]);
  const [isRetrying, setIsRetrying] = useState(false);
  const [isCancelling, setIsCancelling] = useState(false);
  const notifiedBatchRef = useRef<string | null>(null);
  const lastCompletedRef = useRef<number>(0);

  const { execute: runBatchStart, isLocked: isStartingBatch } = useAsyncLock();
  const { execute: runRetry, isLocked: isRetryingBatch } = useAsyncLock();
  const { execute: runCancel, isLocked: isCancellingBatch } = useAsyncLock();

  // Clean up object URLs on unmount or file removal
  const cleanupPreviews = useCallback((previews: LocalFilePreview[]) => {
    previews.forEach((p) => {
      try {
        URL.revokeObjectURL(p.previewUrl);
      } catch {}
    });
  }, []);

  // Handle incoming files from file picker or drag-drop
  const handleFilesAdded = (fileList: FileList | File[]) => {
    const rawArr = Array.from(fileList);
    const valid = rawArr.filter((f) =>
      f.type.startsWith('image/') || /\.(jpg|jpeg|png|webp|heic|avif)$/i.test(f.name)
    );

    if (valid.length === 0) {
      showToast('Please select valid image files (JPEG, PNG, WebP, HEIC).', 'info');
      return;
    }

    const maxAllowed = 20;
    const remainingSlots = maxAllowed - selectedFiles.length;
    if (remainingSlots <= 0) {
      showToast(`Maximum batch size is ${maxAllowed} images.`, 'info');
      return;
    }

    const toAdd = valid.slice(0, remainingSlots);
    const newPreviews: LocalFilePreview[] = toAdd.map((file, i) => {
      const sizeKb = Math.round(file.size / 1024);
      const sizeStr = sizeKb > 1024 ? `${(sizeKb / 1024).toFixed(1)} MB` : `${sizeKb} KB`;
      return {
        file,
        uploadId: generateUploadId(),
        previewUrl: URL.createObjectURL(file),
        name: `Garment ${selectedFiles.length + i + 1}`,
        sizeFormatted: sizeStr,
      };
    });

    setSelectedFiles((prev) => [...prev, ...newPreviews]);

    // Pre-optimize once to < 500 KB using the unified pipeline
    newPreviews.forEach(async (previewItem) => {
      try {
        const opt = await prepareImageForUpload(previewItem.file, { uploadId: previewItem.uploadId });
        setSelectedFiles((curr) =>
          curr.map((item) =>
            item.uploadId === previewItem.uploadId
              ? {
                  ...item,
                  optimizedFile: opt.file,
                  optimizedSizeFormatted: formatBytes(opt.finalSize),
                  savedPercent: Math.round(opt.compressionRatio * 100),
                }
              : item
          )
        );
      } catch {}
    });
  };

  const removeFile = (index: number) => {
    setSelectedFiles((prev) => {
      const target = prev[index];
      if (target) {
        try {
          URL.revokeObjectURL(target.previewUrl);
        } catch {}
      }
      return prev.filter((_, i) => i !== index);
    });
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      handleFilesAdded(e.dataTransfer.files);
    }
  };

  // Submit batch to backend
  const handleStartBatch = async () => {
    if (selectedFiles.length === 0) return;

    await runBatchStart(async () => {
      setIsUploading(true);
      setBatchStatus('uploading');

      try {
        const filesToUpload = selectedFiles.map((s) => s.optimizedFile || s.file);
        const uploadIds = selectedFiles.map((s) => s.uploadId);
        const res = await api.clothing.batchUpload(filesToUpload, {
          category: defaultCategory,
          occasion: defaultOccasion,
          wardrobeGroup,
          uploadIds,
        });

        setBatchId(res.batchId);
        lastCompletedRef.current = 0;
        try {
          sessionStorage.setItem(ACTIVE_BATCH_KEY, res.batchId);
        } catch {}
        window.dispatchEvent(new CustomEvent(BATCH_STARTED_EVENT, { detail: { batchId: res.batchId } }));

        showToast(`Batch queued: ${res.totalItems} images processing in background.`, 'success');
        cleanupPreviews(selectedFiles);
        setSelectedFiles([]);
        setBatchStatus('idle');
        onClose();
      } catch (err: any) {
        setBatchStatus('idle');
        showToast(err.message || 'Failed to submit batch upload.', 'info');
      } finally {
        setIsUploading(false);
      }
    });
  };

  // Poll batch status from single consolidated endpoint (continues in background if modal is closed)
  useEffect(() => {
    if (!batchId) return;

    let isSubscribed = true;
    let pollTimeout: any = null;

    const fetchStatus = async () => {
      try {
        const data = await api.clothing.getBatchStatus(batchId);
        if (!isSubscribed) return;

        setBatchStatus(data.status);
        setTotalItems(data.totalItems);
        setCompletedItems(data.completedItems);
        setFailedItems(data.failedItems);
        setProgressPercentage(data.progressPercentage);
        setCurrentProcessingItem(data.currentProcessingItem || null);
        setItems(data.items || []);

        if (data.completedItems > lastCompletedRef.current) {
          lastCompletedRef.current = data.completedItems;
          refreshWardrobe();
        }

        const isTerminal = ['completed', 'partially_completed', 'failed'].includes(data.status);
        if (isTerminal) {
          refreshData();
          if (notifiedBatchRef.current !== batchId) {
            notifiedBatchRef.current = batchId;
            if (data.status === 'completed') {
              showToast(
                `Batch upload complete! ${data.completedItems} item${data.completedItems === 1 ? '' : 's'} ready for review.`,
                'success'
              );
            } else if (data.status === 'partially_completed') {
              showToast(
                `Batch upload finished: ${data.completedItems} succeeded, ${data.failedItems} failed.`,
                'info'
              );
            } else {
              showToast('Batch upload failed. Please retry failed items.', 'error');
            }
          }
          try {
            sessionStorage.removeItem(ACTIVE_BATCH_KEY);
          } catch {}
        } else {
          // Poll again with debounced interval
          pollTimeout = setTimeout(fetchStatus, 2000);
        }
      } catch (err: any) {
        if (!isSubscribed) return;
        // If 404, clear active batch
        if (err.status === 404) {
          try {
            sessionStorage.removeItem(ACTIVE_BATCH_KEY);
          } catch {}
          setBatchId(null);
        } else {
          pollTimeout = setTimeout(fetchStatus, 3000);
        }
      }
    };

    fetchStatus();

    return () => {
      isSubscribed = false;
      if (pollTimeout) clearTimeout(pollTimeout);
    };
  }, [batchId, refreshData, showToast]);

  // Retry failed images
  const handleRetryFailed = async () => {
    if (!batchId) return;
    await runRetry(async () => {
      setIsRetrying(true);
      try {
        const res = await api.clothing.retryBatchFailed(batchId);
        setBatchStatus(res.status || 'processing');
        showToast('Retrying failed items in sequence...', 'info');
      } catch (err: any) {
        showToast(err.message || 'Retry failed.', 'info');
      } finally {
        setIsRetrying(false);
      }
    });
  };

  // Cancel remaining items in active batch
  const handleCancelBatch = async () => {
    if (!batchId) return;
    await runCancel(async () => {
      setIsCancelling(true);
      try {
        const res = await api.clothing.cancelBatch(batchId);
        setBatchStatus(res.status || 'cancelled');
        showToast('Batch processing cancelled.', 'info');
        window.dispatchEvent(new CustomEvent(BATCH_CLEARED_EVENT));
        refreshData();
      } catch (err: any) {
        showToast(err.message || 'Failed to cancel batch.', 'error');
      } finally {
        setIsCancelling(false);
      }
    });
  };

  // Reset modal state
  const handleResetModal = () => {
    cleanupPreviews(selectedFiles);
    setSelectedFiles([]);
    setBatchId(null);
    setBatchStatus('idle');
    setTotalItems(0);
    setCompletedItems(0);
    setFailedItems(0);
    setProgressPercentage(0);
    setCurrentProcessingItem(null);
    setItems([]);
    try {
      sessionStorage.removeItem(ACTIVE_BATCH_KEY);
    } catch {}
  };

  const handleFinishAndClose = () => {
    handleResetModal();
    onClose();
    if (onCompleted) onCompleted();
  };

  const isTerminal = ['completed', 'partially_completed', 'failed', 'cancelled'].includes(batchStatus);
  const isProcessing = ['queued', 'processing'].includes(batchStatus);

  if (!isOpen) return null;

  return (
    <section
      aria-label="Batch Wardrobe Upload"
      className="mb-6 rounded-[3px] bg-white dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] p-5 shadow-xs space-y-5"
    >
      <div className="flex items-start justify-between gap-3 pb-3 border-b border-[#EAE6DD] dark:border-[#343B36]">
        <div>
          <h3 className="font-serif text-lg text-[#232923] dark:text-[#F5F1E8]">
            Batch Upload
          </h3>
          <p className="text-xs text-[#656A63] dark:text-[#A3ABA5]">
            Select multiple clothing photos — AI extraction runs in the background while you browse.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            if (!isProcessing) handleResetModal();
            onClose();
          }}
          className="p-1.5 rounded-[2px] text-[#656A63] hover:text-[#232923] dark:hover:text-[#F5F1E8] cursor-pointer"
          aria-label="Close batch uploader"
        >
          <X className="w-4 h-4" />
        </button>
      </div>
      <div className="space-y-5">
        <input
          ref={fileInputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp,image/heic,image/avif"
          multiple
          className="hidden"
          onChange={(e) => {
            if (e.target.files) handleFilesAdded(e.target.files);
          }}
        />

        {/* STEP 1: FILE SELECTION / PREVIEW STAGE (When no active batch is running) */}
        {batchStatus === 'idle' && (
          <div className="space-y-5">
            {/* Drop Zone */}
            <div
              onDragOver={handleDragOver}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              className="border-2 border-dashed border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E] dark:hover:border-[#79A896] rounded-[3px] p-8 text-center cursor-pointer bg-[#EFEAE0]/50 dark:bg-[#262C28]/50 hover:bg-[#EFEAE0] dark:hover:bg-[#262C28] transition-all"
            >
              <div className="w-12 h-12 mx-auto rounded-[2px] bg-white dark:bg-[#1F2421] flex items-center justify-center text-[#23483E] dark:text-[#79A896] mb-3 border border-[#DDD8CC] dark:border-[#343B36]">
                <Layers className="w-6 h-6" />
              </div>
              <h3 className="font-serif text-lg text-[#232923] dark:text-[#F5F1E8]">
                Drag & drop multiple clothing images here
              </h3>
              <p className="text-xs text-[#656A63] dark:text-[#DDD8CC] mt-1 max-w-sm mx-auto font-sans leading-relaxed">
                Or click to browse files from your device. Select up to 20 images at once.
              </p>
              <div className="mt-4">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  icon={<Upload className="w-3.5 h-3.5" />}
                  className="rounded-[2px] border-[#DDD8CC] uppercase tracking-[0.1em] text-xs"
                  onClick={(e) => {
                    e.stopPropagation();
                    fileInputRef.current?.click();
                  }}
                >
                  Choose Images
                </Button>
              </div>
            </div>

            {/* Selected Previews Grid */}
            {selectedFiles.length > 0 && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-[0.1em] text-[#232923] dark:text-[#F5F1E8]">
                    Selected Images ({selectedFiles.length})
                  </span>
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="text-xs font-semibold uppercase tracking-[0.1em] text-[#23483E] dark:text-[#79A896] hover:underline flex items-center gap-1"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Add More</span>
                  </button>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 max-h-64 overflow-y-auto p-1 border border-[#DDD8CC] dark:border-[#343B36] rounded-[3px]">
                  {selectedFiles.map((item, idx) => (
                    <div
                      key={idx}
                      className="group relative rounded-[2px] border border-[#DDD8CC] dark:border-[#343B36] overflow-hidden bg-white dark:bg-[#1F2421]"
                    >
                      <div className="aspect-square bg-[#EFEAE0] dark:bg-[#262C28] overflow-hidden flex items-center justify-center">
                        <img
                          src={item.previewUrl}
                          alt={item.name}
                          className="w-full h-full object-cover"
                        />
                      </div>
                      <div className="p-2">
                        <p className="text-[11px] font-medium text-[#232923] dark:text-[#F5F1E8] truncate font-serif">
                          Photo {idx + 1}
                        </p>
                        <div className="flex items-center justify-between text-[10px] text-[#656A63] font-sans">
                          <span>{item.sizeFormatted}</span>
                          {item.savedPercent !== undefined && item.savedPercent > 0 && (
                            <span className="text-emerald-600 font-semibold">
                              -{item.savedPercent}%
                            </span>
                          )}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => removeFile(idx)}
                        className="absolute top-1.5 right-1.5 p-1 rounded-[2px] bg-black/60 text-white hover:bg-[#23483E] transition-all opacity-90 group-hover:opacity-100 cursor-pointer"
                        title="Remove image"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </div>
                  ))}
                </div>

                {/* Batch Defaults */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-[0.08em] text-[#232923] dark:text-[#F5F1E8] mb-1">
                      Default Category
                    </label>
                    <select
                      value={defaultCategory}
                      onChange={(e) => setDefaultCategory(e.target.value)}
                      className="w-full text-xs rounded-[2px] border border-[#DDD8CC] dark:border-[#343B36] bg-white dark:bg-[#1F2421] p-2 text-[#232923] dark:text-[#F5F1E8] uppercase tracking-[0.05em]"
                    >
                      <option value="Tops">Tops & Shirts</option>
                      <option value="Bottoms">Bottoms & Pants</option>
                      <option value="Indian Ethnic">Indian Ethnic</option>
                      <option value="Dresses">Dresses & Skirts</option>
                      <option value="Outerwear">Outerwear & Jackets</option>
                      <option value="Footwear">Footwear</option>
                      <option value="Accessories">Accessories</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold uppercase tracking-[0.08em] text-[#232923] dark:text-[#F5F1E8] mb-1">
                      Default Occasion
                    </label>
                    <select
                      value={defaultOccasion}
                      onChange={(e) => setDefaultOccasion(e.target.value)}
                      className="w-full text-xs rounded-[2px] border border-[#DDD8CC] dark:border-[#343B36] bg-white dark:bg-[#1F2421] p-2 text-[#232923] dark:text-[#F5F1E8]"
                    >
                      <option value="">Auto-detect from image</option>
                      {CANONICAL_OCCASION_GROUPS.filter((g) => g.categoryKey !== 'other').map((group) => (
                        <optgroup key={group.categoryKey} label={group.name}>
                          {group.occasions.map((occ) => (
                            <option key={occ.id} value={occ.id}>
                              {occ.name}
                            </option>
                          ))}
                        </optgroup>
                      ))}
                    </select>
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-semibold uppercase tracking-[0.08em] text-[#232923] dark:text-[#F5F1E8] mb-1">
                      Collection
                    </label>
                    <div className="grid grid-cols-2 gap-2">
                      <button
                        type="button"
                        onClick={() => setWardrobeGroup('daily_work')}
                        className={`p-2.5 rounded-[2px] border text-left text-xs transition-colors cursor-pointer ${
                          wardrobeGroup === 'daily_work'
                            ? 'bg-[#EBD386]/50 border-[#23483E] text-[#232923] font-semibold'
                            : 'bg-white dark:bg-[#1F2421] border-[#DDD8CC] dark:border-[#343B36] text-[#656A63]'
                        }`}
                      >
                        Daily Rotation
                      </button>
                      <button
                        type="button"
                        onClick={() => setWardrobeGroup('luxury_special')}
                        className={`p-2.5 rounded-[2px] border text-left text-xs transition-colors cursor-pointer ${
                          wardrobeGroup === 'luxury_special'
                            ? 'bg-[#23483E] border-[#23483E] text-white font-semibold'
                            : 'bg-white dark:bg-[#1F2421] border-[#DDD8CC] dark:border-[#343B36] text-[#656A63]'
                        }`}
                      >
                        Luxury Clothing (Occasion Vault)
                      </button>
                    </div>
                  </div>
                </div>

                {/* Submit Action */}
                <div className="flex items-center justify-end gap-3 pt-4 border-t border-[#DDD8CC] dark:border-[#343B36]">
                  <Button variant="outline" size="sm" onClick={handleResetModal} className="rounded-[2px] border-[#DDD8CC] uppercase tracking-[0.1em] text-xs">
                    Clear Selection
                  </Button>
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={handleStartBatch}
                    isLoading={isStartingBatch || isUploading}
                    loadingText="Submitting Batch..."
                    disabled={selectedFiles.length === 0}
                    icon={<ArrowRight className="w-4 h-4" />}
                    className="rounded-[2px] bg-[#23483E] hover:bg-[#1A362E] text-white uppercase tracking-[0.14em] text-xs font-semibold"
                  >
                    Start Batch Upload ({selectedFiles.length} Pieces)
                  </Button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* STEP 2: ACTIVE PROGRESS / QUEUE PROCESSING STAGE */}
        {(isProcessing || isTerminal) && (
          <div className="space-y-5">
            {/* Top Batch Status Header */}
            <div className="p-4 bg-[#EFEAE0] dark:bg-[#262C28] rounded-[3px] border border-[#DDD8CC] dark:border-[#343B36] space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <span className="text-[9px] uppercase font-sans tracking-[0.14em] text-[#656A63] dark:text-[#79A896]">
                    Sequential Batch Processing
                  </span>
                  <h4 className="font-serif text-base text-[#232923] dark:text-[#F5F1E8] mt-0.5">
                    {isTerminal
                      ? 'Batch Processing Complete'
                      : currentProcessingItem
                      ? `Processing Item ${currentProcessingItem.sequence_order + 1} of ${totalItems}`
                      : 'Sequential Queue Active'}
                  </h4>
                </div>
                <div className="text-right">
                  <span className="text-xs font-sans font-bold text-[#232923] dark:text-[#F5F1E8]">
                    {completedItems} / {totalItems} completed
                  </span>
                  {failedItems > 0 && (
                    <span className="block text-[10px] font-sans font-semibold text-rose-600 dark:text-rose-400">
                      {failedItems} failed
                    </span>
                  )}
                </div>
              </div>

              {/* Progress Bar */}
              <div className="w-full bg-[#DDD8CC] dark:bg-[#343B36] h-1.5 rounded-[1px] overflow-hidden">
                <div
                  className={`h-full transition-all duration-500 ${
                    failedItems > 0 && isTerminal
                      ? 'bg-amber-600'
                      : 'bg-[#23483E] dark:bg-[#79A896]'
                  }`}
                  style={{ width: `${progressPercentage}%` }}
                />
              </div>

              {/* Current Sub-stage callout and Cancel action */}
              {!isTerminal && (
                <div className="flex items-center justify-between pt-1">
                  {currentProcessingItem ? (
                    <div className="flex items-center gap-2 text-xs text-[#656A63] dark:text-[#79A896] font-sans">
                      <Loader2 className="w-3.5 h-3.5 animate-spin text-[#23483E] dark:text-[#79A896]" />
                      <span>
                        Current Stage:{' '}
                        <strong>{STAGE_LABELS[currentProcessingItem.stage] || currentProcessingItem.stage}</strong>
                      </span>
                    </div>
                  ) : (
                    <span className="text-xs text-[#656A63]">Processing queue...</span>
                  )}
                  <button
                    type="button"
                    onClick={handleCancelBatch}
                    disabled={isCancelling}
                    className="text-xs text-rose-600 hover:text-rose-700 dark:text-rose-400 font-medium underline uppercase tracking-[0.08em]"
                  >
                    {isCancelling ? 'Cancelling...' : 'Cancel Batch'}
                  </button>
                </div>
              )}
            </div>

            {/* Item-by-item sequential queue listing */}
            <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
              {items.map((item) => {
                const isReady =
                  item.status === 'ready_for_review' ||
                  item.status === 'predictions_ready' ||
                  item.status === 'manual_review_required' ||
                  item.status === 'completed';
                const isItemProcessing = !isReady && (item.status === 'processing' || item.stage === 'analyzing_clothing' || item.stage === 'claimed_by_worker');
                const isItemFailed = item.status === 'failed';
                const isItemQueued = !isReady && !isItemProcessing && !isItemFailed;

                return (
                  <div
                    key={item.clothing_id}
                    className={`flex items-center gap-3 p-2.5 rounded-[2px] border transition-all ${
                      isItemProcessing
                        ? 'bg-[#EFEAE0] dark:bg-[#262C28] border-[#23483E] shadow-xs'
                        : isReady
                        ? 'bg-white dark:bg-[#1F2421] border-[#DDD8CC] dark:border-[#343B36]'
                        : isItemFailed
                        ? 'bg-rose-50/50 dark:bg-rose-950/20 border-rose-200 dark:border-rose-900/40'
                        : 'bg-white dark:bg-[#1F2421] border-[#DDD8CC] dark:border-[#343B36] opacity-60'
                    }`}
                  >
                    {/* Thumbnail preview */}
                    <div className="w-10 h-10 rounded-[2px] bg-[#EFEAE0] dark:bg-[#262C28] overflow-hidden flex-shrink-0 flex items-center justify-center border border-[#DDD8CC] dark:border-[#343B36]">
                      <img
                        src={item.original_image_url}
                        alt={item.name}
                        className={`w-full h-full object-cover ${isReady ? '' : 'opacity-80'}`}
                      />
                    </div>

                    {/* Metadata */}
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-[10px] font-sans font-bold text-[#656A63]">
                          #{item.sequence_order + 1}
                        </span>
                        <p className="text-xs font-serif text-[#232923] dark:text-[#F5F1E8] truncate">
                          Garment {item.sequence_order + 1}
                        </p>
                      </div>
                      <p className="text-[10px] text-[#656A63] font-sans truncate">
                        {isItemFailed
                          ? item.error || 'Processing encountered an error'
                          : STAGE_LABELS[item.stage] || item.stage}
                        {item.duration_seconds > 0 ? ` (${item.duration_seconds}s)` : ''}
                      </p>
                    </div>

                    {/* Status Pill */}
                    <div className="flex-shrink-0">
                      {isReady && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-[2px] text-[9px] uppercase tracking-[0.1em] font-medium bg-emerald-50 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300 border border-emerald-300/40">
                          <CheckCircle2 className="w-3 h-3" />
                          <span>Ready</span>
                        </span>
                      )}
                      {isItemProcessing && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-[2px] text-[9px] uppercase tracking-[0.1em] font-medium bg-[#232923] text-white dark:bg-[#F5F1E8] dark:text-[#232923] animate-pulse">
                          <Loader2 className="w-3 h-3 animate-spin" />
                          <span>Active</span>
                        </span>
                      )}
                      {isItemQueued && (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-[2px] text-[9px] uppercase tracking-[0.1em] font-medium bg-[#EFEAE0] text-[#656A63] dark:bg-[#262C28] dark:text-[#79A896] border border-[#DDD8CC] dark:border-[#343B36]">
                          Queued
                        </span>
                      )}
                      {isItemFailed && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-[2px] text-[9px] uppercase tracking-[0.1em] font-medium bg-rose-50 text-rose-800 dark:bg-rose-950 dark:text-rose-300 border border-rose-300/40">
                          <AlertCircle className="w-3 h-3" />
                          <span>Failed</span>
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* STEP 3: TERMINAL SUMMARY ACTIONS */}
            {isTerminal && (
              <div className="p-4 bg-[#EFEAE0] dark:bg-[#262C28] rounded-[3px] border border-[#DDD8CC] dark:border-[#343B36] flex items-center justify-between gap-3">
                <div className="text-xs">
                  <span className="font-serif text-sm font-semibold text-[#232923] dark:text-[#F5F1E8]">
                    {completedItems} of {totalItems} items ready in Wardrobe.
                  </span>
                  {failedItems > 0 && (
                    <span className="text-[#656A63] block text-[11px] font-sans">
                      {failedItems} item(s) could not be segmented automatically.
                    </span>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  {failedItems > 0 && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={handleRetryFailed}
                      isLoading={isRetryingBatch || isRetrying}
                      loadingText="Retrying..."
                      icon={<RefreshCw className="w-3.5 h-3.5" />}
                      className="rounded-[2px] border-[#DDD8CC] uppercase tracking-[0.1em] text-xs"
                    >
                      Retry Failed
                    </Button>
                  )}
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={handleFinishAndClose}
                    icon={<CheckCircle2 className="w-3.5 h-3.5" />}
                    className="rounded-[2px] bg-[#23483E] hover:bg-[#1A362E] text-white uppercase tracking-[0.14em] text-xs font-semibold"
                  >
                    Go to Wardrobe
                  </Button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
};
