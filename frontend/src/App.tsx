import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { Layout } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { ApplicationsPage } from "./pages/ApplicationsPage";
import { EnvironmentsPage } from "./pages/EnvironmentsPage";
import { PipelinesPage } from "./pages/PipelinesPage";
import { DockerPage } from "./pages/DockerPage";
import { KubernetesPage } from "./pages/KubernetesPage";
import { InfrastructurePage } from "./pages/InfrastructurePage";
import { ObservabilityPage } from "./pages/ObservabilityPage";
import { SecurityPage } from "./pages/SecurityPage";
import { UsersPage } from "./pages/UsersPage";

const queryClient = new QueryClient();

function AppRoutes() {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-forge-bg text-sm text-slate-400">
        Validando sessão...
      </div>
    );
  }

  if (!user) {
    return <LoginPage />;
  }

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/applications" element={<ApplicationsPage />} />
        <Route path="/environments" element={<EnvironmentsPage />} />
        <Route path="/pipelines" element={<PipelinesPage />} />
        <Route path="/docker" element={<DockerPage />} />
        <Route path="/kubernetes" element={<KubernetesPage />} />
        <Route path="/infrastructure" element={<InfrastructurePage mode="terraform" />} />
        <Route path="/automation" element={<InfrastructurePage mode="ansible" />} />
        <Route path="/monitoring" element={<ObservabilityPage tab="monitoring" />} />
        <Route path="/logs" element={<ObservabilityPage tab="logs" />} />
        <Route path="/incidents" element={<ObservabilityPage tab="incidents" />} />
        <Route path="/security" element={<SecurityPage />} />
        <Route path="/notifications" element={<UsersPage mode="notifications" />} />
        <Route path="/users" element={<UsersPage mode="users" />} />
        <Route path="/settings" element={<UsersPage mode="settings" />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
