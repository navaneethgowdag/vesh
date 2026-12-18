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
import {
  ClothingPrediction,
  ClothingAttributesData,
} from '../../types';
import { SearchableCombobox } from './SearchableCombobox';
import { CanonicalOccasionSelector } from './CanonicalOccasionSelector';
import { toCanonicalOccasionId } from '../../constants/occasions';
import defaultClassMappings from '../../data/classMappings.json';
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
  const { execute: runSave, isLocked: isSaving } = useAsyncLock();

  // Class mappings: defaults from static JSON with runtime sync from backend
  const [classOptions, setClassOptions] = useState<Record<string, string[]>>(defaultClassMappings);

  // Workflow State
  const [step, setStep] = useState<UploadStep>('idle');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [localPreviewUrl, setLocalPreviewUrl] = useState<string | null>(null);
  const [activeItemId, setActiveItemId] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Garment Basic Information
  const [name, setName] = useState('');
  const [brand, setBrand] = useState('');

  // 9 Supported Multi-Task EfficientNet-B0 Model Attributes
  // 1. Garment identification
  const [articleType, setArticleType] = useState('Shirts');
  const [masterCategory, setMasterCategory] = useState('Apparel');
  const [subCategory, setSubCategory] = useState('Topwear');

  // 2. Appearance
  const [baseColour, setBaseColour] = useState('Black');
  const [pattern, setPattern] = useState('Solid');

  // 3. Catalog context (multi-value canonical season, usage & occasions)
  const [seasons, setSeasons] = useState<string[]>([]);
  const [usages, setUsages] = useState<string[]>([]);
  const [occasions, setOccasions] = useState<string[]>([]);
  const [possiblySuitableOccasions, setPossiblySuitableOccasions] = useState<string[]>([]);
  const [suitabilityStatus, setSuitabilityStatus] = useState<string>('unknown');
  const [reviewReasons, setReviewReasons] = useState<string[]>([]);
  const [isLuxury, setIsLuxury] = useState(false);

  // Raw AI Prediction and Confidence Map
  const [rawPrediction, setRawPrediction] = useState<ClothingPrediction | null>(null);
  const [editedFields, setEditedFields] = useState<Set<string>>(new Set());

  // File input refs
  const fileInputRef = useRef<HTMLInputElement>(null);
  const cameraInputRef = useRef<HTMLInputElement>(null);

  // Fetch latest attribute options on open
  useEffect(() => {
    if (isOpen) {
      api.clothing
        .getAttributeOptions()
        .then((opts) => {
          if (opts && Object.keys(opts).length > 0) {
            setClassOptions(opts);
          }
        })
        .catch(() => {
          // Fall back gracefully to bundled defaultClassMappings
        });
    }
  }, [isOpen]);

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
      setName('');
      setBrand('');
      setArticleType('Shirts');
      setMasterCategory('Apparel');
      setSubCategory('Shirts');
      setBaseColour('Black');
      setPattern('Solid');
      setSeasons([]);
      setUsages([]);
      setOccasions([]);
      setPossiblySuitableOccasions([]);
      setSuitabilityStatus('unknown');
      setReviewReasons([]);
      setIsLuxury(false);
      setRawPrediction(null);
      setEditedFields(new Set());
    }
  }, [isOpen]);

  const markEdited = (field: string) => {
    setEditedFields((prev) => new Set(prev).add(field));
  };

  // Extract confidence and alternatives helper
  const getFieldMeta = (fieldSnake: string) => {
    if (!rawPrediction || !rawPrediction.prediction_scores) {
      return { confidence: undefined, alternatives: [] as { label: string; confidence: number }[], reviewRequired: false };
    }
    const scoreData = rawPrediction.prediction_scores[fieldSnake];
    if (!scoreData) {
      return { confidence: undefined, alternatives: [], reviewRequired: false };
    }
    return {
      confidence: typeof scoreData.confidence === 'number' ? scoreData.confidence : undefined,
      alternatives: Array.isArray(scoreData.alternatives) ? scoreData.alternatives : [],
      reviewRequired: Boolean(scoreData.review_required),
    };
  };

  // Populate attributes from backend prediction payload
  const populateAttributesFromPrediction = (pred: any, resolvedName?: string) => {
    setRawPrediction(pred);
    const attrs = pred.predicted_attributes || {};
    const norm = pred.normalized_attributes || {};
    const cleanVal = (v: any): string | undefined => {
      if (v === null || v === undefined) return undefined;
      const s = String(v).trim();
      return ['nan', 'none', 'null', ''].includes(s.toLowerCase()) ? undefined : s;
    };

    // 1. Garment identification
    const art = cleanVal(norm.article_type) || cleanVal(attrs.article_type) || cleanVal(pred.predicted_category);
    if (art) setArticleType(art);

    const mast = cleanVal(norm.master_category) || cleanVal(attrs.master_category) || cleanVal(pred.category_group);
    if (mast) setMasterCategory(mast);

    const sub = cleanVal(norm.subcategory) || cleanVal(attrs.subcategory) || cleanVal(attrs.sub_category);
    if (sub) setSubCategory(sub);

    // 2. Appearance
    const col = cleanVal(norm.color) || cleanVal(attrs.base_colour) || cleanVal(attrs.primary_color) || cleanVal(attrs.color);
    if (col) setBaseColour(col);

    const pat = cleanVal(norm.pattern) || cleanVal(attrs.pattern);
    if (pat) setPattern(pat);

    // 3. Multi-value season & usage (preserve empty [] when unknown — never fabricate)
    if (Array.isArray(norm.season)) {
      setSeasons(norm.season);
    } else if (Array.isArray(attrs.seasons)) {
      setSeasons(attrs.seasons);
    } else {
      const s = cleanVal(attrs.season);
      setSeasons(s ? [s] : []);
    }

    if (Array.isArray(norm.usage)) {
      setUsages(norm.usage);
    } else if (Array.isArray(attrs.usages)) {
      setUsages(attrs.usages);
    } else {
      const u = cleanVal(attrs.usage) || cleanVal(attrs.occasion);
      setUsages(u && u !== 'Unclassified' ? [u] : []);
    }

    const rawOccs =
      (Array.isArray(pred.suitable_occasions) && pred.suitable_occasions) ||
      (Array.isArray(norm.suitable_occasions) && norm.suitable_occasions) ||
      (Array.isArray(attrs.suitable_occasions) && attrs.suitable_occasions) ||
      (Array.isArray(attrs.occasions) && attrs.occasions) ||
      (Array.isArray(pred.occasion_tags) && pred.occasion_tags) ||
      [];
    setOccasions(Array.from(new Set(rawOccs.map((x: any) => toCanonicalOccasionId(String(x))).filter(Boolean))));
    const rawPossibly = pred.possibly_suitable_occasions || attrs.possibly_suitable_occasions || [];
    setPossiblySuitableOccasions(
      Array.isArray(rawPossibly)
        ? Array.from(new Set(rawPossibly.map((x: any) => toCanonicalOccasionId(String(x))).filter(Boolean)))
        : []
    );
    setSuitabilityStatus(pred.suitability_status || attrs.suitability_status || 'unknown');
    setReviewReasons(Array.isArray(pred.review_reasons) ? pred.review_reasons : []);

    // Default item name if empty
    if (!name.trim()) {
      const artName = art || 'Garment';
      const colName = col || '';
      setName(resolvedName || `${colName} ${artName}`.trim());
    }
  };

  // Step 1 & 2: Handle user image selection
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

        if (res.prediction) {
          populateAttributesFromPrediction(res.prediction);
        } else {
          // Fallback fetch if prediction not returned directly
          const attrData: ClothingAttributesData = await api.clothing.getAttributes(res.itemId);
          if (attrData.original_prediction) {
            populateAttributesFromPrediction(attrData.original_prediction);
          }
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

  // Step 3: Finalize and save confirmed clothing attributes
  const handleSaveToWardrobe = async () => {
    if (!activeItemId) {
      showToast('No active clothing item to save.', 'info');
      return;
    }

    await runSave(async () => {
      setStep('saving');
      try {
        const verifiedAttributes = {
          name: name.trim() || `${baseColour} ${articleType}`,
          article_type: articleType,
          master_category: masterCategory,
          sub_category: subCategory,
          subcategory: subCategory,
          base_colour: baseColour,
          color: baseColour,
          pattern: pattern,
          seasons: seasons,
          usages: usages,
          suitable_occasions: occasions,
          occasions: occasions,
          occasion_tags: occasions,
          season: seasons.length > 0 ? seasons.join(', ') : null,
          usage: usages.length > 0 ? usages[0] : null,
          brand: brand.trim() || null,
          primary_color: baseColour,
          occasion: occasions.length > 0 ? occasions[0] : (usages.length > 0 ? usages[0] : 'Unclassified'),
          is_vault_item: isLuxury,
          is_luxury: isLuxury,
          wear_tier: isLuxury ? 'luxury_special' : 'daily',
          wardrobe_groups: isLuxury ? ['luxury_special'] : ['daily_work'],
        };

        await api.clothing.finalize(activeItemId, verifiedAttributes);
        await refreshData();

        showToast(`"${verifiedAttributes.name}" added to your wardrobe!`, 'success');
        onClose();
      } catch (err: any) {
        setStep('review');
        const msg = err.message || 'Failed to save item to wardrobe.';
        showToast(msg, 'info');
      }
    });
  };

  const originalImageUrl = activeItemId ? api.clothing.getOriginalImageUrl(activeItemId) : localPreviewUrl;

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

        {/* ------------------------------------------------------------- */}
        {/* STEP 3: ATTRIBUTE REVIEW & PERSISTENCE FORM */}
        {/* ------------------------------------------------------------- */}
        {(step === 'review' || step === 'saving') && (
          <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-start">
            {/* Left Column: Original Photograph Display & AI Confidence */}
            <div className="md:col-span-5 space-y-3.5">
              <div className="rounded-[3px] overflow-hidden border border-[#DDD8CC] dark:border-[#343B36] bg-[#EFEAE0] dark:bg-[#262C28] aspect-[3/4] relative shadow-xs group">
                {originalImageUrl ? (
                  <img
                    src={originalImageUrl}
                    alt={name || 'Uploaded Garment'}
                    className="w-full h-full object-cover transition-transform duration-300 group-hover:scale-102"
                  />
                ) : (
                  <div className="w-full h-full flex items-center justify-center text-[#656A63]">
                    <Shirt className="w-12 h-12" />
                  </div>
                )}

                <div className="absolute top-2.5 left-2.5">
                  <span className="text-[10px] uppercase font-sans font-semibold tracking-wider px-2 py-0.5 rounded-[2px] bg-[#232923]/85 text-white backdrop-blur-xs">
                    Original Photo
                  </span>
                </div>
              </div>

              {/* Garment Details Summary */}
              <div className="p-3.5 rounded-[3px] bg-[#FFFFFF] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] space-y-2 text-xs">
                <div className="flex items-center justify-between font-semibold text-[#232923] dark:text-[#F5F1E8]">
                  <span className="font-sans">Detected Attributes</span>
                </div>
                <p className="text-[11px] text-[#656A63] dark:text-[#A3ABA5] leading-relaxed">
                  Review and adjust any garment details below before saving to your wardrobe.
                </p>
                <div className="flex items-center justify-between text-[11px] text-[#23483E] dark:text-[#79A896] pt-2 border-t border-[#DDD8CC]/60 dark:border-[#343B36]/60">
                  <span>Ready to save</span>
                </div>
              </div>
            </div>

            {/* Right Column: 9 AI-Extracted Attributes Grouped Sensibly */}
            <div className="md:col-span-7 space-y-5">
              {/* Basic Name & Brand Row */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 pb-4 border-b border-[#DDD8CC] dark:border-[#343B36]">
                <div className="space-y-1.5">
                  <label className="block text-[11px] font-sans font-bold uppercase tracking-wider text-[#656A63] dark:text-[#A3ABA5]">
                    Garment Name *
                  </label>
                  <input
                    type="text"
                    value={name}
                    onChange={(e) => {
                      setName(e.target.value);
                      markEdited('name');
                    }}
                    placeholder="e.g. Navy Oxford Cotton Shirt"
                    className="w-full bg-[#FFFFFF] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] rounded-[3px] px-3.5 py-2 text-xs sm:text-sm text-[#232923] dark:text-[#F5F1E8] min-h-[40px] focus:outline-none focus:border-[#23483E] focus:ring-1 focus:ring-[#23483E] transition-colors"
                  />
                </div>

                <div className="space-y-1.5">
                  <label className="block text-[11px] font-sans font-bold uppercase tracking-wider text-[#656A63] dark:text-[#A3ABA5]">
                    Brand (Optional)
                  </label>
                  <input
                    type="text"
                    value={brand}
                    onChange={(e) => {
                      setBrand(e.target.value);
                      markEdited('brand');
                    }}
                    placeholder="e.g. Zara, Uniqlo, Levi's"
                    className="w-full bg-[#FFFFFF] dark:bg-[#1F2421] border border-[#DDD8CC] dark:border-[#343B36] rounded-[3px] px-3.5 py-2 text-xs sm:text-sm text-[#232923] dark:text-[#F5F1E8] min-h-[40px] focus:outline-none focus:border-[#23483E] focus:ring-1 focus:ring-[#23483E] transition-colors"
                  />
                </div>
              </div>

              {/* ----------------------------------------------------------- */}
              {/* GROUP 1: GARMENT IDENTIFICATION */}
              {/* ----------------------------------------------------------- */}
              <div className="space-y-3">
                <div className="flex items-center justify-between pb-1.5 border-b border-[#DDD8CC] dark:border-[#343B36]">
                  <div className="flex items-center gap-1.5">
                    <Tag className="w-3.5 h-3.5 text-[#23483E] dark:text-[#79A896]" />
                    <h4 className="font-serif text-sm font-semibold text-[#232923] dark:text-[#F5F1E8]">
                      1. Garment Identification
                    </h4>
                  </div>
                  <span className="text-[10px] font-sans text-[#656A63] dark:text-[#A3ABA5]">
                    Primary Anatomy
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  {/* Article Type (142 classes) */}
                  <SearchableCombobox
                    label="Article Type"
                    value={articleType}
                    options={classOptions.article_type || []}
                    onChange={(val) => {
                      setArticleType(val);
                      markEdited('article_type');
                    }}
                    confidence={getFieldMeta('article_type').confidence}
                    reviewRequired={getFieldMeta('article_type').reviewRequired}
                    isEdited={editedFields.has('article_type')}
                    alternatives={getFieldMeta('article_type').alternatives}
                    placeholder="Select article type..."
                    required
                  />

                  {/* Subcategory (45 classes) */}
                  <SearchableCombobox
                    label="Subcategory"
                    value={subCategory}
                    options={classOptions.sub_category || []}
                    onChange={(val) => {
                      setSubCategory(val);
                      markEdited('sub_category');
                    }}
                    confidence={getFieldMeta('sub_category').confidence}
                    reviewRequired={getFieldMeta('sub_category').reviewRequired}
                    isEdited={editedFields.has('sub_category')}
                    alternatives={getFieldMeta('sub_category').alternatives}
                    placeholder="Select subcategory..."
                    required
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  {/* Master Category (7 classes) */}
                  <SearchableCombobox
                    label="Master Category"
                    value={masterCategory}
                    options={classOptions.master_category || []}
                    onChange={(val) => {
                      setMasterCategory(val);
                      markEdited('master_category');
                    }}
                    confidence={getFieldMeta('master_category').confidence}
                    reviewRequired={getFieldMeta('master_category').reviewRequired}
                    isEdited={editedFields.has('master_category')}
                    alternatives={getFieldMeta('master_category').alternatives}
                    placeholder="Select category..."
                    required
                  />
                </div>
              </div>

              {/* ----------------------------------------------------------- */}
              {/* GROUP 2: APPEARANCE */}
              {/* ----------------------------------------------------------- */}
              <div className="space-y-3">
                <div className="flex items-center justify-between pb-1.5 border-b border-[#DDD8CC] dark:border-[#343B36]">
                  <div className="flex items-center gap-1.5">
                    <Palette className="w-3.5 h-3.5 text-[#23483E] dark:text-[#79A896]" />
                    <h4 className="font-serif text-sm font-semibold text-[#232923] dark:text-[#F5F1E8]">
                      2. Appearance
                    </h4>
                  </div>
                  <span className="text-[10px] font-sans text-[#656A63] dark:text-[#A3ABA5]">
                    Visual Aesthetics
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  {/* Base Colour (46 classes) */}
                  <SearchableCombobox
                    label="Base Colour"
                    value={baseColour}
                    options={classOptions.base_colour || []}
                    onChange={(val) => {
                      setBaseColour(val);
                      markEdited('base_colour');
                    }}
                    confidence={getFieldMeta('base_colour').confidence}
                    reviewRequired={getFieldMeta('base_colour').reviewRequired}
                    isEdited={editedFields.has('base_colour')}
                    alternatives={getFieldMeta('base_colour').alternatives}
                    placeholder="Select base colour..."
                    required
                  />

                  {/* Pattern (16 classes) */}
                  <SearchableCombobox
                    label="Pattern"
                    value={pattern}
                    options={classOptions.pattern || []}
                    onChange={(val) => {
                      setPattern(val);
                      markEdited('pattern');
                    }}
                    confidence={getFieldMeta('pattern').confidence}
                    reviewRequired={getFieldMeta('pattern').reviewRequired}
                    isEdited={editedFields.has('pattern')}
                    alternatives={getFieldMeta('pattern').alternatives}
                    placeholder="Select pattern..."
                    required
                  />
                </div>
              </div>

              {/* ----------------------------------------------------------- */}
              {/* GROUP 3: CATALOG CONTEXT */}
              {/* ----------------------------------------------------------- */}
              <div className="space-y-3">
                <div className="flex items-center justify-between pb-1.5 border-b border-[#DDD8CC] dark:border-[#343B36]">
                  <div className="flex items-center gap-1.5">
                    <Compass className="w-3.5 h-3.5 text-[#23483E] dark:text-[#79A896]" />
                    <h4 className="font-serif text-sm font-semibold text-[#232923] dark:text-[#F5F1E8]">
                      3. Catalog Context & Styling
                    </h4>
                  </div>
                  <span className="text-[10px] font-sans text-[#656A63] dark:text-[#A3ABA5]">
                    Styling Context
                  </span>
                </div>

                <div className="space-y-4">
                  {/* Multi-select Season */}
                  <div>
                    <div className="flex items-center justify-between mb-1.5">
                      <label className="text-xs font-medium text-[#232923] dark:text-[#F5F1E8]">
                        Suitable Seasons
                      </label>
                      {seasons.length === 0 && (
                        <span className="text-[10px] font-sans text-amber-700 dark:text-amber-300">
                          Unknown — please confirm
                        </span>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {(classOptions.season || ['All Seasons', 'Summer', 'Winter', 'Spring', 'Autumn']).map((opt) => {
                        const selected = seasons.includes(opt);
                        return (
                          <button
                            key={opt}
                            type="button"
                            onClick={() => {
                              markEdited('seasons');
                              setSeasons((prev) =>
                                prev.includes(opt) ? prev.filter((x) => x !== opt) : [...prev, opt]
                              );
                            }}
                            className={`px-2.5 py-1 text-xs rounded-[2px] border transition-colors ${
                              selected
                                ? 'bg-[#232923] text-[#F5F1E8] border-[#232923] dark:bg-[#F5F1E8] dark:text-[#232923] dark:border-[#F5F1E8] font-medium'
                                : 'bg-white dark:bg-[#19131C] text-[#5C535E] dark:text-[#C5BAC2] border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E]'
                            }`}
                          >
                            {opt}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Multi-select Usage */}
                  <div>
                    <div className="flex items-center justify-between mb-1.5">
                      <label className="text-xs font-medium text-[#232923] dark:text-[#F5F1E8]">
                        Usage Suitability
                      </label>
                      {usages.length === 0 && (
                        <span className="text-[10px] font-sans text-amber-700 dark:text-amber-300">
                          Unknown — select one or more
                        </span>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {(classOptions.usage || ['Casual', 'Smart Casual', 'Formal', 'Party', 'Sports', 'Ethnic']).map((opt) => {
                        const selected = usages.includes(opt);
                        return (
                          <button
                            key={opt}
                            type="button"
                            onClick={() => {
                              markEdited('usages');
                              setUsages((prev) =>
                                prev.includes(opt) ? prev.filter((x) => x !== opt) : [...prev, opt]
                              );
                            }}
                            className={`px-2.5 py-1 text-xs rounded-[2px] border transition-colors ${
                              selected
                                ? 'bg-[#23483E] text-[#F5F1E8] border-[#23483E] dark:bg-[#79A896] dark:text-[#232923] dark:border-[#79A896] font-medium'
                                : 'bg-white dark:bg-[#19131C] text-[#5C535E] dark:text-[#C5BAC2] border-[#DDD8CC] dark:border-[#343B36] hover:border-[#23483E]'
                            }`}
                          >
                            {opt}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Full Canonical Occasion Selector */}
                  <CanonicalOccasionSelector
                    selectedOccasions={occasions}
                    possiblySuitableOccasions={possiblySuitableOccasions}
                    suitabilityStatus={suitabilityStatus}
                    reviewReasons={reviewReasons}
                    onChange={(nextOccs) => {
                      markEdited('occasions');
                      setOccasions(nextOccs);
                    }}
                  />

                  {/* Collection Selection: Daily Rotation vs Luxury Clothing */}
                  <div>
                    <label className="block text-xs font-sans font-semibold text-[#232923] dark:text-[#F5F1E8] mb-2">
                      Where should this garment belong?
                    </label>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      <button
                        type="button"
                        onClick={() => setIsLuxury(false)}
                        className={`p-3 rounded-[4px] border text-left transition-all cursor-pointer ${
                          !isLuxury
                            ? 'bg-[#EBD386]/55 border-[#23483E] text-[#232923] dark:bg-[#EBD386]/20 dark:text-[#F5F1E8] ring-1 ring-[#23483E]'
                            : 'bg-[#F5F1E8] dark:bg-[#171A18] border-[#DDD8CC] dark:border-[#343B36] text-[#656A63] dark:text-[#A3ABA5]'
                        }`}
                      >
                        <span className="block text-xs font-bold text-[#232923] dark:text-[#F5F1E8]">
                          Daily Rotation
                        </span>
                        <span className="block text-[11px] mt-0.5 leading-snug">
                          Include in everyday outfit recommendations.
                        </span>
                      </button>

                      <button
                        type="button"
                        onClick={() => setIsLuxury(true)}
                        className={`p-3 rounded-[4px] border text-left transition-all cursor-pointer ${
                          isLuxury
                            ? 'bg-[#23483E] border-[#23483E] text-[#F5F1E8]'
                            : 'bg-[#F5F1E8] dark:bg-[#171A18] border-[#DDD8CC] dark:border-[#343B36] text-[#656A63] dark:text-[#A3ABA5]'
                        }`}
                      >
                        <span className="block text-xs font-bold">
                          Luxury Clothing
                        </span>
                        <span className="block text-[11px] mt-0.5 leading-snug opacity-90">
                          Keep in Occasion Vault for special occasions.
                        </span>
                      </button>
                    </div>
                  </div>
                </div>
              </div>

              {/* Modal Action Buttons */}
              <div className="pt-4 border-t border-[#DDD8CC] dark:border-[#343B36] flex items-center justify-between gap-3">
                <Button
                  variant="outline"
                  size="md"
                  onClick={onClose}
                  disabled={isSaving || step === 'saving'}
                  className="rounded-[2px] border-[#DDD8CC] uppercase tracking-[0.12em] text-xs font-sans"
                >
                  Cancel
                </Button>

                <Button
                  variant="primary"
                  size="md"
                  onClick={handleSaveToWardrobe}
                  isLoading={isSaving || step === 'saving'}
                  loadingText="Saving to Wardrobe..."
                  disabled={!activeItemId}
                  icon={<Check className="w-4 h-4" />}
                  className="rounded-[2px] bg-[#23483E] hover:bg-[#1A362E] text-white uppercase tracking-[0.14em] text-xs font-semibold shadow-xs"
                >
                  Save to Wardrobe
                </Button>
              </div>
            </div>
          </div>
        )}
      </div>
    </Modal>
  );
};
