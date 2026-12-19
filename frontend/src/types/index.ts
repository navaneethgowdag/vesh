export type ClothingCategory =
  | 'Tops'
  | 'Bottoms'
  | 'Dresses'
  | 'Outerwear'
  | 'Shoes'
  | 'Accessories'
  | 'Bags';

export type StyleVibe =
  | 'Minimal'
  | 'Casual'
  | 'Streetwear'
  | 'Formal'
  | 'Vintage'
  | 'Sporty'
  | 'Smart Casual'
  | 'Trendy'
  | 'Boho'
  | 'Old Money'
  | 'Classic'
  | 'Quiet Luxury';

export type Occasion =
  | 'Casual Daily'
  | 'Work & Office'
  | 'Date Night'
  | 'Weekend Outing'
  | 'Party & Evening'
  | 'Travel & Airport'
  | 'Gym & Active'
  | 'Formal Event'
  | 'Everyday'
  | 'Home'
  | 'Casual Outing'
  | 'College'
  | 'Family Gathering'
  | 'Office'
  | 'Business Meeting'
  | 'Presentation'
  | 'Interview'
  | 'Conference'
  | 'Professional Event'
  | 'Dinner'
  | 'Party & Night Out'
  | 'Birthday & Celebration'
  | 'Gala & Black Tie'
  | 'Wedding'
  | 'Wedding Reception'
  | 'Engagement'
  | 'Festival & Cultural'
  | 'Cultural Event'
  | 'Gym & Workout'
  | 'Running'
  | 'Sports'
  | 'Vacation'
  | 'Solemn & Memorial'
  | 'Custom Occasion'
  | (string & {});

export type Season = 'Spring' | 'Summer' | 'Autumn' | 'Winter' | 'All-Season';

export type ClothingColor =
  | 'White'
  | 'Black'
  | 'Beige'
  | 'Brown'
  | 'Cognac'
  | 'Navy'
  | 'Grey'
  | 'Olive'
  | 'Sage'
  | 'Denim Blue'
  | 'Terracotta'
  | 'Burgundy'
  | 'Cream'
  | 'Pastel Pink';

export interface StylePreference {
  styles: StyleVibe[];
  staplePieces: string[];
  lifestyle: string;
  favoriteColors: string[];
  climatePreference: 'Warm' | 'Moderate' | 'Cool';
  fitPreference: 'Relaxed / Oversized' | 'Tailored / Slim' | 'Classic / Regular';
}

export interface User {
  id: string;
  name: string;
  username: string;
  email: string;
  avatar: string;
  location?: string;
  wardrobeCount: number;
  isVerified?: boolean;
  gender?: string;
  avatarStyle?: string;
  onboarding_completed?: boolean;
  has_password?: boolean;
  weather_mode?: 'automatic' | 'off' | 'gps' | 'city';
  weather_city?: string;
  setup_stage?: 'profile' | 'preferences' | null;
  preferences: StylePreference;
  joinedDate: string;
}

export interface ClothingItem {
  id: string;
  name: string;
  category: ClothingCategory;
  color: ClothingColor;
  secondaryColor?: string;
  secondary_color?: string;
  fit?: string;
  size?: string;
  pattern?: string;
  style: StyleVibe;
  season: Season;
  brand?: string;
  image: string;
  imageUrl?: string;
  image_url?: string;
  material?: string;
  notes?: string;
  createdAt: string;
  timesWorn?: number;
  lastWorn?: string;
  tags?: string[];
  isFavorite?: boolean;
  processingStatus?: string;
  processingStage?: string;
  reviewRequired?: boolean;
  originalImageUrl?: string;
  preferredImageUrl?: string;
  thumbnailUrl?: string;
  mediaAssetId?: string;
  signedImageUrl?: string;
  isFinalized?: boolean;
  formality?: number;
  verifiedAttributes?: Record<string, any>;
  sleeveType?: string;
  neckline?: string;
  categoryGroup?: string;
  articleType?: string;
  masterCategory?: string;
  seasons?: string[];
  usages?: string[];
  attributeConfidence?: Record<string, number | null>;
  attributeProvenance?: Record<string, string>;
  attributeConfirmationStatus?: string;
  wearCountSinceWash?: number;
  wear_count_since_wash?: number;
  lastWornOn?: string;
  last_worn_on?: string;
  laundryStatus?: 'clean' | 'in_laundry' | 'unavailable';
  laundry_status?: 'clean' | 'in_laundry' | 'unavailable';
  laundryStartedOn?: string;
  laundry_started_on?: string;
  availableFrom?: string;
  available_from?: string;
  maxWearsOverride?: number | null;
  max_wears_override?: number | null;
  washDaysOverride?: number | null;
  wash_days_override?: number | null;
  trackLaundry?: boolean;
  track_laundry?: boolean;
  wearTier?: 'daily' | 'elevated' | 'luxury_special';
  wear_tier?: 'daily' | 'elevated' | 'luxury_special';
  isVaultItem?: boolean;
  is_vault_item?: boolean;
  isLuxury?: boolean;
  is_luxury?: boolean;
  wardrobeGroups?: string[];
  wardrobe_groups?: string[];
  suitableOccasions?: string[];
  suitable_occasions?: string[];
  suitabilityStatus?: string;
  occasionSuitability?: Record<string, any>;
  purchasePrice?: number;
  purchase_price?: number;
  purchaseDate?: string;
  purchase_date?: string;
  careType?: 'machine_wash' | 'hand_wash' | 'dry_clean_only' | 'delicate';
  care_type?: 'machine_wash' | 'hand_wash' | 'dry_clean_only' | 'delicate';
  specialUseRestriction?: 'none' | 'special_occasions_only' | 'custom_occasions_only';
  special_use_restriction?: 'none' | 'special_occasions_only' | 'custom_occasions_only';
  reservedStatus?: 'available' | 'reserved' | 'in_care';
  reserved_status?: 'available' | 'reserved' | 'in_care';
  costPerWear?: number;
  cost_per_wear?: number;
  provenance?: Record<string, 'ai_predicted' | 'user_confirmed' | 'manually_entered' | string>;
}

export interface CategoryLaundryOverride {
  max_wears?: number;
  wash_days?: number;
  track_laundry?: boolean;
}

export interface LaundrySettings {
  default_max_wears: number;
  default_wash_days: number;
  category_overrides: Record<string, CategoryLaundryOverride>;
  same_item_cooldown_days: number;
  auto_return_from_laundry: boolean;
}

export type ProcessingStage =
  | 'uploaded'
  | 'queued'
  | 'claimed_by_worker'
  | 'analyzing_clothing'
  | 'predictions_ready'
  | 'understanding_garment'
  | 'ready_for_review'
  | 'completed'
  | 'failed';

export interface GarmentProcessingStatus {
  itemId: string;
  status: string;
  stage: ProcessingStage | string;
  reviewRequired: boolean;
  durationSeconds: number;
  errorMessage?: string;
  originalImageUrl: string;
}

export interface ColorPaletteItem {
  name: string;
  hex: string;
  percentage: number;
  rgb?: number[];
  delta_e?: number;
}

export interface CategoryAlternative {
  category: string;
  score: number;
  display_name: string;
}

export interface ClothingPrediction {
  id?: string;
  clothing_id: string;
  user_id?: string;
  model_name: string;
  model_version: string;
  input_image_source: string;
  predicted_category: string;
  category_group?: string;
  category_score: number;
  category_alternatives: CategoryAlternative[];
  predicted_attributes: Record<string, any>;
  prediction_scores: Record<string, any>;
  color_palette: ColorPaletteItem[];
  created_at?: string;
}

export interface ClothingCorrection {
  id: string;
  clothing_id: string;
  attribute_name: string;
  predicted_value?: string;
  corrected_value: string;
  created_at?: string;
}

export interface ClothingAttributesData {
  clothing_id: string;
  is_finalized: boolean;
  current_attributes: {
    name?: string;
    article_type?: string;
    master_category?: string;
    sub_category?: string;
    gender?: string;
    base_colour?: string;
    usage?: string;
    age_group?: string;
    category: string;
    category_group?: string;
    category_display?: string;
    primary_color: string;
    primary_hex?: string;
    secondary_color?: string;
    secondary_hex?: string;
    pattern?: string;
    style?: string;
    season?: string;
    occasion?: string;
    formality?: number;
    fabric?: string;
    brand?: string;
    category_specific?: Record<string, any>;
  };
  original_prediction?: ClothingPrediction;
  corrections_count: number;
  corrections: ClothingCorrection[];
}

export interface OutfitPieceReference {
  slot: 'top' | 'bottom' | 'shoes' | 'outerwear' | 'accessory' | 'bag';
  item: ClothingItem;
}

export interface Outfit {
  id: string;
  title: string;
  name?: string;
  description?: string;
  pieces: ClothingItem[];
  clothing_items?: any[];
  occasion: Occasion;
  style: StyleVibe;
  season: Season;
  weatherFitTemp?: number;
  score?: number;
  image?: string;
  tags: string[];
  createdAt: string;
}

export interface Weather {
  city: string;
  country: string;
  temp: number;
  feelsLike: number;
  condition: 'Sunny' | 'Partly Cloudy' | 'Cloudy' | 'Light Rain' | 'Breezy' | 'Clear Night' | '';
  icon: string;
  humidity: number;
  windSpeed: number; // km/h
  uvIndex: number;
  highTemp: number;
  lowTemp: number;
  summary: string;
  rainProbability?: number;
  weatherProfile?: {
    umbrella_action?: 'none' | 'optional' | 'recommended';
    rainwear_action?: 'none' | 'optional' | 'recommended';
    sunglasses_action?: 'none' | 'optional' | 'recommended';
    needs_removable_layer?: boolean;
    thermal_band?: string;
    explanations?: string[];
  };
}

export interface LearnedPreferences {
  id?: string;
  userId?: string;
  user_id?: string;
  styleScores?: Record<string, number>;
  colorScores?: Record<string, number>;
  style_scores?: Record<string, number>;
  color_scores?: Record<string, number>;
  categoryScores?: Record<string, number>;
  occasionScores?: Record<string, number>;
  seasonScores?: Record<string, number>;
  confidenceScore?: number;
  confidence?: number;
  interactionCount?: number;
  total_interactions?: number;
  topStyles?: Array<{ name?: string; style?: string; score: number }>;
  top_styles?: Array<{ name?: string; style?: string; score: number }>;
  topColors?: Array<{ name?: string; color?: string; score: number }>;
  top_colors?: Array<{ name?: string; color?: string; score: number }>;
  evidence_summary?: string;
  updatedAt?: string;
}

export interface RecommendationExplanation {
  weatherMatch: string;
  styleMatch: string;
  wardrobeMatch: string;
  occasionMatch: string;
}

export interface ComplementSuggestion {
  id: string;
  clothing_id?: string | null;
  name: string;
  category: string;
  article_type?: string;
  role?: string;
  color?: string;
  image_url?: string | null;
  is_owned: boolean;
  is_optional?: boolean;
  suggestion_type: 'owned_accessory' | 'missing_accessory' | 'contextual_product' | string;
  score?: number;
  reason: string;
}

export interface WeatherSuggestion {
  id: string;
  clothing_id?: string | null;
  type: string;
  title: string;
  weather_trigger: string;
  is_owned: boolean;
  image_url?: string | null;
  message: string;
}

export interface ContextualGapSuggestion {
  gap_id?: string;
  title: string;
  category: string;
  priority: string;
  reason: string;
  suggested_garments?: string[];
}

export interface DiscoverProductItem {
  id: string;
  title: string;
  brand: string;
  merchant: string;
  price: number;
  currency: string;
  image_url: string;
  product_url: string;
  category: string;
  color?: string;
  match_reason?: string;
}

export interface Recommendation {
  id: string;
  outfit: Outfit;
  score: number;
  weatherCompatibility: number;
  styleCompatibility: number;
  occasionCompatibility: number;
  explanation: RecommendationExplanation;
  reasons: string[];
  recommendedAt: string;
  wornStatus?: 'suggested' | 'worn' | 'skipped';
  status?: 'active' | 'reused' | 'limited' | 'no_fresh_combinations' | 'no_items' | 'partial_outfit' | 'stale';
  isReused?: boolean;
  reusedReason?: string | null;
  freshAlternativesAvailable?: boolean;
  historyWindowDays?: number;
  emptyReason?: {
    message: string;
    action?: string;
    earliest_return?: string;
    missing_slots?: string[];
    filter_counts?: Record<string, any>;
  };
  empty_reason?: {
    message: string;
    action?: string;
    earliest_return?: string;
    missing_slots?: string[];
    filter_counts?: Record<string, any>;
  };
  canWear?: boolean;
  can_wear?: boolean;
  missingSlots?: string[];
  missing_slots?: string[];
  missingComponents?: Array<{ slot: string; reason?: string; message?: string; severity?: string; suggested_type?: string }>;
  missing_components?: Array<{ slot: string; reason?: string; message?: string; severity?: string; suggested_type?: string }>;
  filterCounts?: Record<string, any>;
  filter_counts?: Record<string, any>;
  reasoning?: Record<string, any>;
  complements?: ComplementSuggestion[];
  weatherSuggestions?: WeatherSuggestion[];
  wardrobeGaps?: ContextualGapSuggestion[];
  discoverProducts?: DiscoverProductItem[];
  productDiscoveryStatus?: {
    is_live_configured: boolean;
    provider_name?: string;
    status: string;
    message: string;
  } | null;
  weatherStatus?: {
    available: boolean;
    city?: string;
    temp?: number;
    feels_like?: number;
    humidity?: number;
    condition?: string;
    icon?: string;
    uv_index?: number;
    wind_speed?: number;
    rain_probability?: number;
    high_temp?: number;
    low_temp?: number;
    is_rainy?: boolean;
    is_cloudy?: boolean;
    is_sunny?: boolean;
    status: string;
    message?: string;
  } | null;
  modelDiagnostics?: Record<string, any> | null;
}

export interface UserSettings {
  account: {
    name: string;
    username: string;
    email: string;
    location: string;
  };
  preferences: {
    styles: StyleVibe[];
    preferredColors: ClothingColor[];
    avoidedColors?: string[];
    dislikedStyles?: string[];
    personalizationEnabled?: boolean;
    diversityPreference?: 'balanced' | 'high' | 'low';
    avoidRecentlyWornDays?: number;
    clothingSizes: {
      tops: string;
      bottoms: string;
      shoes: string;
    };
    favoriteCategories: ClothingCategory[];
  };
  appearance: {
    theme: 'light' | 'dark' | 'system';
  };
}


export interface CalendarEvent {
  id: string;
  userId?: string;
  user_id?: string;
  eventDate?: string; // YYYY-MM-DD
  event_date?: string; // YYYY-MM-DD
  startTime?: string;
  start_time?: string;
  endTime?: string;
  end_time?: string;
  wornItemId?: string;
  eventType?: 'planned_outfit' | 'outfit_worn' | 'special_event' | string;
  event_type?: 'planned_outfit' | 'outfit_worn' | 'special_event' | string;
  outfitId?: string;
  outfit_id?: string;
  recommendationId?: string;
  recommendation_id?: string;
  occasion?: string;
  notes?: string;
  status: 'scheduled' | 'completed' | 'cancelled' | string;
  createdAt?: string;
  created_at?: string;
  updatedAt?: string;
  updated_at?: string;
  outfit?: Outfit;

  // Google Calendar extension
  title?: string;
  display_title?: string;
  description?: string;
  location?: string;
  timezone?: string;
  isAllDay?: boolean;
  is_all_day?: boolean;
  googleCalendarId?: string;
  google_calendar_id?: string;
  googleEventId?: string;
  google_event_id?: string;
  eventSource?: 'google' | 'tailorbird' | string;
  event_source?: 'google' | 'tailorbird' | string;
  lastSyncedAt?: string;
  last_synced_at?: string;

  // Inferred Fashion & Context
  inferredOccasion?: string;
  inferred_occasion?: string;
  inferredFormality?: number;
  inferred_formality?: number;
  inferredDressCode?: string;
  inferred_dress_code?: string;
  inferredContext?: Record<string, any>;
  inferred_context?: Record<string, any>;
}

export interface GoogleCalendarStatus {
  is_connected: boolean;
  google_email?: string;
  selected_calendars: string[];
  last_sync_time?: string;
  sync_status: 'idle' | 'syncing' | 'error' | string;
  last_sync_error?: string;
  event_count: number;
}

export interface GoogleCalendarItem {
  id: string;
  summary: string;
  primary: boolean;
  backgroundColor?: string;
  accessRole?: string;
}

export interface GoogleCalendarSyncResult {
  status: string;
  synced_at: string;
  events_imported: number;
  events_updated: number;
  events_cancelled: number;
  message: string;
}

export interface DayAgendaSummary {
  date: string;
  event_count: number;
  events: CalendarEvent[];
  is_outfit_change_recommended: boolean;
  reason: string;
  suggested_overall_occasion: string;
  suggested_dress_code: string;
  formality_range: number[];
}

// ---------------------------------------------------------------------------
// Weekly Outfit Planner Types
// ---------------------------------------------------------------------------
export type WeeklyDayStatus = 'planned' | 'accepted' | 'rejected' | 'worn' | 'needs_manual_selection';

export interface WeeklyPlanDay {
  id: string;
  weekly_plan_id: string;
  plan_date: string;
  outfit_id?: string;
  outfit?: Outfit;
  calendar_event_id?: string;
  status: WeeklyDayStatus;
  recommendation_explanation?: string;
  calendar?: {
    event_title?: string | null;
    occasion: string;
    source: 'llm' | 'rules' | 'default';
  } | null;
  explanation_data?: {
    summary?: string;
    reasons?: string[];
    calendar?: {
      event_title?: string | null;
      occasion: string;
      source: 'llm' | 'rules' | 'default';
    } | null;
    score?: number;
    reasoning?: Record<string, any>;
    context?: {
      weather?: string;
      temperature?: number;
      occasion?: string;
      season?: string;
      event_category?: string;
      dress_code?: string;
      color_harmony?: string;
      color_explanation?: string;
      color_swatches?: ColorSwatch[];
      contrast_balance?: string;
      reasons?: string[];
    };
    needs_items?: boolean;
    manual?: boolean;
    status?: string;
    requested_occasion?: string;
    occasion?: string;
    reason?: string;
    missing_categories?: string[];
    suggested_additions?: string[];
    fallback_level?: number;
    reused_garments?: Array<{ id: string; name: string; category?: string }>;
    wardrobe_limitation?: string | null;
  };
  created_at: string;
  updated_at: string;
}

export interface WeeklyPlan {
  id: string;
  user_id: string;
  week_start_date: string;
  week_end_date: string;
  status: string;
  days: WeeklyPlanDay[];
  created_at: string;
  updated_at: string;
}

// ---------------------------------------------------------------------------
// Wardrobe Gap Analysis Types
// ---------------------------------------------------------------------------
export interface WardrobeGapItem {
  gap_id?: string;
  category: string;
  title: string;
  priority: 'High' | 'Medium' | 'Low' | string;
  reason: string;
  evidence: string;
  occasions: string[];
  suggested_garments: string[];
  suggested_item_type?: string;
  existing_coverage?: string;
  potential_combinations?: string[];
  recommended_colors?: string[];
  recommended_styles?: string[];
  budget_suitability?: string;
  citations?: string[];
  confidence: number;
}

export interface StructuredStylistReply {
  summary: string;
  recommendations: string[];
  wardrobe_pairings: string[];
}

export interface AskTailorBirdResponse {
  answer: string;
  structured_reply?: StructuredStylistReply | null;
  security_blocked?: boolean;
  citations: string[];
  suggested_pairings: string[];
  related_gaps: string[];
  suggested_followups: string[];
  provider: string;
  model: string;
}

export interface KnowledgeSourceItem {
  title: string;
  category?: string;
  source?: string;
  summary?: string;
  chunk_count: number;
}

export interface WardrobeGapAnalysis {
  total_items: number;
  category_distribution: Record<string, number>;
  formality_distribution: {
    casual: number;
    smart_casual: number;
    formal: number;
  };
  color_distribution: {
    neutrals: number;
    accents: number;
    breakdown?: Record<string, number>;
  };
  occasions_distribution?: Record<string, number>;
  wear_stats: {
    recently_worn_30_days?: number;
    unworn_garments?: number;
    recently_worn?: number;
    never_or_rarely_worn?: number;
  };
  gaps: WardrobeGapItem[];
  last_analyzed_at: string;
  is_balanced: boolean;
}

// ---------------------------------------------------------------------------
// Colour Coordination Types
// ---------------------------------------------------------------------------
export interface ColorSwatch {
  garment_id?: string;
  garment_name?: string;
  color_name: string;
  normalized?: string;
  hex: string;
  is_neutral: boolean;
  category: string;
}

// ---------------------------------------------------------------------------
// Occasion Vault Types
// ---------------------------------------------------------------------------
export interface VaultSettingsUpdate {
  wear_tier?: 'daily' | 'elevated' | 'luxury_special';
  is_luxury?: boolean;
  purchase_price?: number;
  purchase_date?: string;
  care_type?: 'machine_wash' | 'hand_wash' | 'dry_clean_only' | 'delicate';
  special_use_restriction?: 'none' | 'special_occasions_only' | 'custom_occasions_only';
  reserved_status?: 'available' | 'reserved' | 'in_care';
  notes?: string;
  wardrobe_groups?: string[];
  suitable_occasions?: string[];
}

export interface VaultReserveToggleRequest {
  reserved: boolean;
  reserved_for_event_id?: string;
  reserved_date?: string;
}

export interface VaultEventPrepRequest {
  event_name: string;
  occasion: string;
  attendee_role?: string;
  event_date?: string;
  calendar_event_id?: string;
}

export interface VaultEventPrepResponse {
  eligible_vault_items: ClothingItem[];
  event_name: string;
  occasion: string;
  readiness_score: number;
  status: 'ready' | 'needs_prep' | 'action_required' | 'needs_attention' | 'partial';
  recommended_combinations: Array<{
    pieces: ClothingItem[];
    style_notes: string;
  }>;
  care_reminders: Array<{
    item_id: string;
    item_name: string;
    care_type: string;
    action: string;
  }>;
  missing_components: Array<{
    slot: string;
    message?: string;
    reason?: string;
  }>;
}

export interface VaultAnalyticsResponse {
  total_vault_items: number;
  luxury_items_count: number;
  elevated_items_count: number;
  reserved_items_count: number;
  total_valuation: number;
  average_cost_per_wear: number;
  care_type_breakdown: Record<string, number>;
  most_worn_luxury: Array<{
    id: string;
    name: string;
    times_worn: number;
    cost_per_wear: number;
  }>;
}

