import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "sonner";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "@/components/Layout";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { ApiError } from "@/lib/api";
import Compare from "@/pages/Compare";
import Home from "@/pages/Home";
import Listings from "@/pages/Listings";
import PropertyDetail from "@/pages/PropertyDetail";
import { Login, Register } from "@/pages/Auth";
import { About, Contact, Help, NotFound } from "@/pages/Static";
import { DashboardLayout } from "@/pages/dashboard/DashboardLayout";
import { Appointments, Favorites, MyEnquiries, Notifications, Overview, Profile } from "@/pages/dashboard/Consumer";
import { AdminLayout } from "@/pages/admin/AdminLayout";
import AdminOverview from "@/pages/admin/AdminOverview";
import AdminProperties from "@/pages/admin/AdminProperties";
import AdminListingStatus from "@/pages/admin/AdminListingStatus";
import { AdminEnquiries, AdminUsers } from "@/pages/admin/AdminUsersEnquiries";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      retry: (count, error) => !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 2,
    },
  },
});

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="properties" element={<Listings />} />
        <Route path="properties/:id" element={<PropertyDetail />} />
        <Route path="compare" element={<Compare />} />
        <Route path="about" element={<About />} />
        <Route path="contact" element={<Contact />} />
        <Route path="help" element={<Help />} />
        <Route path="login" element={<Login />} />
        <Route path="register" element={<Register />} />
        <Route element={<ProtectedRoute roles={["CONSUMER"]} />}>
          <Route path="dashboard" element={<DashboardLayout />}>
            <Route index element={<Overview />} />
            <Route path="favorites" element={<Favorites />} />
            <Route path="enquiries" element={<MyEnquiries />} />
            <Route path="appointments" element={<Appointments />} />
            <Route path="notifications" element={<Notifications />} />
            <Route path="profile" element={<Profile />} />
          </Route>
        </Route>
        <Route element={<ProtectedRoute roles={["ADMIN", "AGENT"]} />}>
          <Route path="admin" element={<AdminLayout />}>
            <Route index element={<AdminOverview />} />
            <Route path="properties" element={<AdminProperties />} />
            <Route path="listing-status" element={<AdminListingStatus />} />
            <Route path="enquiries" element={<AdminEnquiries />} />
            <Route element={<ProtectedRoute roles={["ADMIN"]} />}>
              <Route path="users" element={<AdminUsers />} />
            </Route>
          </Route>
        </Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
      <Toaster position="top-right" richColors closeButton />
    </QueryClientProvider>
  );
}
