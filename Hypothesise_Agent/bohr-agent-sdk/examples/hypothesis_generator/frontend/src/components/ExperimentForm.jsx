import { useState } from 'react'

const EXAMPLE_TOPICS = [
  "Effect of dropout on CNN accuracy for image classification",
  "Compare CNN vs Transformer models on CIFAR-10",
  "LSTM vs GRU for time series prediction",
  "Impact of batch normalization on deep learning performance",
  "Comparison of optimization algorithms for neural networks"
]

const DOMAIN_EXAMPLES = {
  ml: [
    "Effect of dropout on CNN accuracy for image classification",
    "Compare CNN vs Transformer models on CIFAR-10",
    "LSTM vs GRU for time series prediction",
    "Impact of batch normalization on deep learning performance",
    "Comparison of optimization algorithms for neural networks",
  ],
  biology: [
    "Effect of temperature on enzyme activity in cellular metabolism",
    "CRISPR-Cas9 gene editing efficiency in mammalian cells",
    "Impact of pH on protein folding and aggregation dynamics",
    "Comparison of PCR amplification protocols for low-template DNA",
    "Effect of nutrient concentration on bacterial growth rate",
  ],
  civil: [
    "Structural integrity of reinforced concrete under seismic loading",
    "Comparison of sustainable building materials for thermal insulation",
    "Analysis of bridge load distribution under varying traffic patterns",
    "Effect of soil composition on foundation settlement behavior",
    "Optimization of water treatment plant filtration efficiency",
  ],
  electrical: [
    "Effect of switching frequency on DC-DC converter efficiency",
    "Comparison of MPPT algorithms for solar panel systems",
    "Analysis of electromagnetic interference in PCB trace routing",
    "Impact of temperature on Li-ion battery charge cycle capacity",
    "Optimal control strategies for brushless DC motor torque",
  ],
  chemistry: [
    "Catalytic efficiency of platinum vs palladium in hydrogen fuel cells",
    "Effect of solvent polarity on nucleophilic substitution kinetics",
    "Comparison of green synthesis methods for silver nanoparticles",
    "Analysis of polymer chain length on tensile and yield strength",
    "Electrochemical CO2 reduction using novel bimetallic catalysts",
  ],
  physics: [
    "Quantum entanglement fidelity in photonic waveguide systems",
    "Turbulent flow characterization in microfluidic channels",
    "Effect of magnetic field strength on superconductor critical temperature",
    "Comparison of optical cavity designs for semiconductor laser efficiency",
    "Gravitational wave detection sensitivity via interferometer optimization",
  ],
}

function ExperimentForm({ onGenerate, generating, disabled }) {
  const [topic, setTopic] = useState('')
  const [maxPapers, setMaxPapers] = useState(3)
  const [useMockData, setUseMockData] = useState(false)

  const handleSubmit = (e) => {
    e.preventDefault()
    if (topic.trim()) {
      onGenerate({
        topic: topic.trim(),
        maxPapers,
        useMockData
      })
    }
  }

  const loadExample = (exampleTopic) => {
    setTopic(exampleTopic)
  }

  return (
    <div className="experiment-form">
      <h2>Design Parameters</h2>
      
      <form onSubmit={handleSubmit}>
        <div className="form-group">
          <label htmlFor="topic">Research Topic *</label>
          <textarea
            id="topic"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="Enter your research question or experiment description..."
            rows={4}
            required
            disabled={disabled || generating}
          />
        </div>

        <div className="form-group">
          <label htmlFor="maxPapers">Max Papers</label>
          <input
            type="number"
            id="maxPapers"
            value={maxPapers}
            onChange={(e) => setMaxPapers(parseInt(e.target.value))}
            min={1}
            max={10}
            disabled={disabled || generating}
          />
          <small>Number of research papers to analyze</small>
        </div>

        <div className="form-group checkbox-group">
          <label>
            <input
              type="checkbox"
              checked={useMockData}
              onChange={(e) => setUseMockData(e.target.checked)}
              disabled={disabled || generating}
            />
            <span>Use mock data (faster, for testing)</span>
          </label>
        </div>

        <button 
          type="submit" 
          className="btn-primary"
          disabled={disabled || generating || !topic.trim()}
        >
          {generating ? (
            <>
              <span className="spinner"></span>
              Generating...
            </>
          ) : (
            <>
              🚀 Generate Design
            </>
          )}
        </button>
      </form>

      <div className="examples">
        <h3>Example Topics</h3>
        <div className="example-list">
          {EXAMPLE_TOPICS.map((example, index) => (
            <button
              key={index}
              className="example-btn"
              onClick={() => loadExample(example)}
              disabled={disabled || generating}
            >
              {example}
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}

export default ExperimentForm
