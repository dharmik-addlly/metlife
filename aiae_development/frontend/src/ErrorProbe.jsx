import { Component } from "react";

export default class ErrorProbe extends Component {
  state = { error: null };
  static getDerivedStateFromError(error) {
    return { error };
  }
  render() {
    if (this.state.error) {
      return (
        <pre id="probe">
          {this.state.error?.message}
          {"\n"}
          {this.state.error?.stack?.slice(0, 400)}
        </pre>
      );
    }
    return this.props.children;
  }
}
