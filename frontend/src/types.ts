export type Role = "CONSUMER" | "AGENT" | "ADMIN";
export type ListingType = "SALE" | "RENT";
export type PropertyType = "APARTMENT" | "VILLA" | "INDEPENDENT_HOUSE" | "BUILDER_FLOOR" | "PLOT" | "STUDIO";
export type Furnishing = "UNFURNISHED" | "SEMI_FURNISHED" | "FURNISHED";
export type ListingStatus = "DRAFT" | "ACTIVE" | "UNDER_OFFER" | "SOLD" | "RENTED" | "ARCHIVED";
export type EnquiryStatus = "PENDING" | "CONTACTED" | "SCHEDULED" | "COMPLETED" | "CANCELLED";

export interface User {
  id: string;
  email: string;
  role: Role;
  is_active: boolean;
  full_name: string;
  phone: string | null;
  city: string | null;
  about: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  user: User;
}

export interface Locality { id: string; name: string; slug: string; city: string; state: string; latitude: number; longitude: number }
export interface Amenity { id: string; name: string; slug: string; icon: string | null }
export interface PropertyImage { id: string; url: string; alt_text: string; position: number; is_primary: boolean }

export interface PropertySummary {
  id: string;
  title: string;
  property_type: PropertyType;
  listing_type: ListingType;
  price: string;
  area_sqft: number;
  bedrooms: number;
  bathrooms: number;
  furnishing_status: Furnishing;
  locality: Locality;
  address: string;
  latitude: number;
  longitude: number;
  status: ListingStatus;
  is_demo: boolean;
  favorite_count: number;
  created_at: string;
  images: PropertyImage[];
  primary_image_url: string | null;
  distance_m?: number | null;
}

export interface PropertyDetail extends PropertySummary {
  description: string;
  agent_id: string;
  agent_name: string;
  view_count: number;
  updated_at: string;
  amenities: Amenity[];
  price_history: { price: string; changed_at: string }[];
}

export interface PropertyPage { items: PropertySummary[]; total: number; page: number; page_size: number; total_pages: number; next_cursor: string | null; unknown_localities?: string[] }

export interface SmartSearchResult {
  filters: {
    listing_type: ListingType | null;
    property_type: PropertyType[];
    bedrooms: number[];
    min_price: string | null;
    max_price: string | null;
    locality: string[];
    furnishing_status: Furnishing | null;
    q: string | null;
  };
  source: "model" | "rules";
  summary: string;
  unknown_locations?: string[];
  notes?: string[];
}

export interface Favorite { property_id: string; created_at: string }

export interface HistoryEntry { from_status: string | null; to_status: EnquiryStatus; changed_by: string | null; note: string | null; created_at: string }
export interface Appointment { id: string; enquiry_id: string; scheduled_at: string; status: "REQUESTED" | "CONFIRMED" | "CANCELLED" | "COMPLETED"; notes: string | null; created_at: string }
export interface AppointmentWithEnquiry extends Appointment { property_title: string | null; property_locality: string | null; contact_name: string }
export interface Enquiry {
  id: string; kind: "PROPERTY" | "GENERAL"; consumer_id: string | null; agent_id: string | null; property_id: string | null;
  property_title: string | null; property_locality: string | null; property_image_url: string | null;
  contact_name: string; contact_email: string | null; contact_phone: string | null; preferred_contact: string; message: string;
  source: "WEB" | "WHATSAPP" | "VOICE" | "CHAT"; budget: string | null;
  status: EnquiryStatus; created_at: string; updated_at: string;
}
export interface EnquiryDetail extends Enquiry { history: HistoryEntry[]; appointments: Appointment[] }
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }

export interface AppNotification { id: string; type: string; title: string; body: string; data: Record<string, string>; is_read: boolean; created_at: string }
export interface NotificationPage { items: AppNotification[]; total: number; unread: number; page: number; page_size: number }
export interface NotificationPrefs { email_enabled: boolean; in_app_enabled: boolean }

export interface Count { status: string; count: number }
export interface PropertyStats { total: number; by_status: Count[]; by_listing_type: Count[]; avg_sale_price: string | null; avg_monthly_rent: string | null; top_localities: Count[] }
export interface EnquiryStats { total: number; by_status: Count[]; daily: { day: string; count: number }[] }
export interface UserStats { total: number; consumers: number; agents: number; admins: number; active: number }
export interface LlmUsage {
  model: string; configured: boolean; total_requests: number; model_requests: number; fallback_requests: number;
  prompt_tokens: number; completion_tokens: number; total_tokens: number; avg_latency_ms: number;
  daily: { day: string; requests: number; tokens: number }[];
}

export interface AskCitation { n: number; label: string; text: string }
export interface AskAnswer { answer: string; source: "model" | "extractive"; grounded: boolean; citations: AskCitation[] }
export interface PriceComparable { id: string; title: string; locality: string; bedrooms: number; area_sqft: number; price: string; price_per_sqft: string }
export interface PriceCheck {
  verdict: "below_market" | "fair" | "above_market" | "well_above_market" | "insufficient_data";
  listing_price_per_sqft: string; market_median_per_sqft: string | null; delta_percent: number | null;
  typical_price_low: string | null; typical_price_high: string | null; comparables_count: number;
  scope: "locality" | "within_5km" | "within_15km" | "none"; comparables: PriceComparable[];
  explanation: string; explanation_source: "model" | "template";
}
export interface Copilot {
  lead: { score: number; level: "hot" | "warm" | "cold"; reasons: string[] };
  summary: string | null; suggested_reply: string | null; source: "model" | "template" | "unavailable";
}

export interface MayaListing {
  id: string; title: string; locality: string; listing_type: "SALE" | "RENT"; property_type: string; bedrooms: number;
  area_sqft: number; price: number; price_spoken: string; furnishing: string; image: string | null;
}
export interface MayaTurn {
  call_id: string; reply: string; results: MayaListing[]; handoff: boolean; lead_saved: boolean; source: "model" | "rules";
  took_ms: number; search_ms: number | null; matches: number | null; tools: string[];
}
export interface MayaVoiceTurn extends MayaTurn { transcript: string; audio_base64: string | null; audio_mime: string | null; stt_ms: number; tts_ms: number }
export interface MayaChannels { whatsapp_number: string | null; voice: boolean; model: boolean }
export interface MayaOverview { calls: number; voice_calls: number; leads: number; human_queue: number; open_gaps: number }
export interface MayaCall {
  id: string; channel: "VOICE" | "CHAT"; status: "ACTIVE" | "ENDED"; turns: number; handoff: boolean; handoff_reason: string | null;
  handoff_resolved: boolean; caller_name: string | null; caller_phone: string | null; lead_enquiry_id: string | null;
  started_at: string; ended_at: string | null; last_message: string | null;
}
export interface MayaCallDetail extends MayaCall {
  transcript: { role: "customer" | "maya"; text: string; ms?: number; tools?: string[] }[];
  gaps: { id: string; question: string; reason: string }[];
}
export interface MayaGap { id: string; call_id: string | null; question: string; reason: string; created_at: string }
