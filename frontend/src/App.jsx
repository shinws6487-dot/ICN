import { Navigate, Route, Routes } from 'react-router-dom'
import { RequireAuth } from './auth.jsx'
import AuthPage from './pages/AuthPage.jsx'
import Home from './pages/Home.jsx'
import Upload from './pages/Upload.jsx'
import Analyzing from './pages/Analyzing.jsx'
import Result from './pages/Result.jsx'
import Compare from './pages/Compare.jsx'
import Community from './pages/Community.jsx'
import GroupFeed from './pages/GroupFeed.jsx'
import GroupMembers from './pages/GroupMembers.jsx'
import NewPost from './pages/NewPost.jsx'
import PostDetail from './pages/PostDetail.jsx'

const guard = (el) => <RequireAuth>{el}</RequireAuth>

export default function App() {
  return (
    <div className="app">
      <Routes>
        <Route path="/login" element={<AuthPage mode="login" />} />
        <Route path="/signup" element={<AuthPage mode="signup" />} />

        <Route path="/" element={guard(<Home />)} />
        <Route path="/upload" element={guard(<Upload />)} />
        <Route path="/analyzing/:id" element={guard(<Analyzing />)} />
        <Route path="/result/:id" element={guard(<Result />)} />
        <Route path="/compare" element={guard(<Compare />)} />

        <Route path="/community" element={guard(<Community />)} />
        <Route path="/community/new" element={guard(<NewPost />)} />
        <Route path="/community/post/:id" element={guard(<PostDetail />)} />
        <Route path="/community/:id" element={guard(<GroupFeed />)} />
        <Route path="/community/:id/members" element={guard(<GroupMembers />)} />

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  )
}
