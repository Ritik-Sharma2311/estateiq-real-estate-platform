import { z } from "zod";

const phone = z.string().regex(/^\+?[0-9 -]{7,18}$/, "Enter a valid phone number");

export const loginSchema = z.object({
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(1, "Password is required"),
});

export const registerSchema = z.object({
  full_name: z.string().trim().min(2, "Enter your full name"),
  email: z.string().email("Enter a valid email address"),
  phone: phone.optional().or(z.literal("")),
  password: z
    .string()
    .min(8, "Use at least 8 characters")
    .regex(/[A-Za-z]/, "Include at least one letter")
    .regex(/\d/, "Include at least one number"),
});

export const enquirySchema = z.object({
  message: z.string().trim().min(10, "Tell the agent a little more (10+ characters)").max(1000),
  phone: phone.optional().or(z.literal("")),
  preferred_contact: z.enum(["EMAIL", "PHONE"]),
});

export const guestEnquirySchema = z.object({
  name: z.string().trim().min(2, "Enter your name").max(120),
  phone: z.string().trim().regex(/^\+?[0-9 -]{7,18}$/, "Enter a valid phone number"),
});

export const contactSchema = z.object({
  name: z.string().trim().min(2, "Enter your name"),
  email: z.string().email("Enter a valid email address"),
  phone: phone.optional().or(z.literal("")),
  message: z.string().trim().min(10, "Message must be at least 10 characters").max(1000),
});

export const profileSchema = z.object({
  full_name: z.string().trim().min(2, "Enter your full name"),
  phone: phone.optional().or(z.literal("")),
  city: z.string().max(80).optional(),
  about: z.string().max(500).optional(),
});

export const propertySchema = z.object({
  title: z.string().trim().min(5, "Title needs at least 5 characters").max(200),
  description: z.string().trim().min(10, "Describe the property (10+ characters)").max(5000),
  property_type: z.enum(["APARTMENT", "VILLA", "INDEPENDENT_HOUSE", "BUILDER_FLOOR", "PLOT", "STUDIO"]),
  listing_type: z.enum(["SALE", "RENT"]),
  price: z.coerce.number().positive("Enter a price"),
  area_sqft: z.coerce.number().int().positive("Enter the area"),
  bedrooms: z.coerce.number().int().min(0).max(10),
  bathrooms: z.coerce.number().int().min(0).max(10),
  furnishing_status: z.enum(["UNFURNISHED", "SEMI_FURNISHED", "FURNISHED"]),
  locality_id: z.string().uuid("Select a locality"),
  address: z.string().trim().min(3, "Enter the address").max(300),
  latitude: z.coerce.number().min(-90).max(90),
  longitude: z.coerce.number().min(-180).max(180),
  status: z.enum(["DRAFT", "ACTIVE", "UNDER_OFFER", "SOLD", "RENTED", "ARCHIVED"]),
  amenity_ids: z.array(z.string()),
});

export const appointmentSchema = z.object({
  scheduled_at: z.string().min(1, "Choose a date and time"),
  notes: z.string().max(300).optional(),
});

export type LoginValues = z.infer<typeof loginSchema>;
export type RegisterValues = z.infer<typeof registerSchema>;
export type EnquiryValues = z.infer<typeof enquirySchema>;
export type GuestEnquiryValues = z.infer<typeof guestEnquirySchema>;
export type ContactValues = z.infer<typeof contactSchema>;
export type ProfileValues = z.infer<typeof profileSchema>;
export type PropertyValues = z.infer<typeof propertySchema>;
