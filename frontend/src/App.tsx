import { useState } from 'react';
import { Layout } from './components/Layout';
import { Dashboard } from './pages/Dashboard';
import { SKUIntelligence } from './pages/SKUIntelligence';
import { MarkdownOptimization } from './pages/MarkdownOptimization';
import { ReorderRecommendations } from './pages/ReorderRecommendations';
import { DeadStock } from './pages/DeadStock';
import { AICopilot } from './pages/AICopilot';

function App() {
  const [activeTab, setActiveTab] = useState<string>('dashboard');

  return (
    <Layout activeTab={activeTab} setActiveTab={setActiveTab}>
      {activeTab === 'dashboard' && <Dashboard />}
      {activeTab === 'sku' && <SKUIntelligence />}
      {activeTab === 'markdown' && <MarkdownOptimization />}
      {activeTab === 'reorder' && <ReorderRecommendations />}
      {activeTab === 'deadstock' && <DeadStock />}
      {activeTab === 'copilot' && <AICopilot />}
    </Layout>
  );
}

export default App;
