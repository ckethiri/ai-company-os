import { BrowserRouter, Routes, Route } from 'react-router-dom'
import CompanyHome from './CompanyHome'
import AllProjects from './AllProjects'
import ProjectDashboard from './ProjectDashboard'
import TaskDetail from './TaskDetail'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<CompanyHome />} />
        <Route path="/projects" element={<AllProjects />} />
        <Route path="/projects/:projectId" element={<ProjectDashboard />} />
        <Route path="/projects/:projectId/tasks/:taskId" element={<TaskDetail />} />
      </Routes>
    </BrowserRouter>
  )
}
