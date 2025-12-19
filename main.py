import os
import json
from rich.console import Console
from rich.prompt import Prompt
from rich.panel import Panel
from rich.markdown import Markdown

from ollama_client import generate_response
import tools

console = Console()

# Set the project root for tools.py
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
tools.set_project_root(PROJECT_ROOT)

# --- Agent Classes ---

class BaseAgent:
    def __init__(self, model: str, name: str):
        self.model = model
        self.name = name
        self.history = []

    def _call_llm(self, prompt: str, temperature: float = 0.0) -> str:
        """Calls the LLM and returns the response."""
        with console.status(f"[bold yellow]{self.name} is thinking..."): 
            response = generate_response(prompt, self.model, temperature)
        return response

    def add_to_history(self, role: str, content: str):
        self.history.append({"role": role, "content": content})

class PlannerAgent(BaseAgent):
    def __init__(self, model: str):
        super().__init__(model, "Planner")
        self.tool_schemas = {
            "list_directory": {
                "description": "Lists the names of files and subdirectories within a specified directory path.",
                "parameters": {"path": "str"}
            },
            "read_file": {
                "description": "Reads and returns the content of a specified file.",
                "parameters": {"file_path": "str"}
            },
            "search_file_content": {
                "description": "Searches for a regular expression pattern within the content of files.",
                "parameters": {"pattern": "str", "path": "str (optional)", "include_glob": "str (optional)"}
            },
            "glob": {
                "description": "Finds files matching specific glob patterns.",
                "parameters": {"pattern": "str", "path": "str (optional)"}
            },
            "replace_in_file": {
                "description": "Replaces text within a file.",
                "parameters": {"file_path": "str", "old_string": "str", "new_string": "str", "expected_replacements": "int (optional)"}
            },
            "write_file": {
                "description": "Writes content to a specified file.",
                "parameters": {"file_path": "str", "content": "str"}
            },
            "run_shell_command": {
                "description": "Executes a given shell command.",
                "parameters": {"command": "str"}
            },
        }

    def generate_plan(self, goal: str, context: str = "") -> str:
        """Generates a plan to achieve the given goal."""
        tool_definitions = ""
        for tool_name, schema in self.tool_schemas.items():
            tool_definitions += f"Tool: {tool_name}\n"
            tool_definitions += f"  Description: {schema['description']}\n"
            tool_definitions += f"  Parameters: {json.dumps(schema['parameters'])}\n"
            tool_definitions += "\n"

        prompt = f"""You are a highly intelligent AI planner. Your task is to break down a user's goal into a sequence of actionable steps.
Each step should either be a natural language instruction or a tool call.
When you need to use a tool, respond with a JSON object in the following format:
```json
{{
    "tool": "tool_name",
    "args": {{
        "param1": "value1",
        "param2": "value2"
    }}
}}
```
Available Tools:
{tool_definitions}

Current Goal: {goal}
Context: {context}

Provide your plan as a numbered list of steps. Be concise and direct. If a step involves a tool, provide the JSON.
If the goal is achieved, or you believe no more steps are needed, respond with "GOAL_ACHIEVED: [Summary of achievement]".
Example Plan:
1. Understand the current directory structure.
2. {{ "tool": "list_directory", "args": {{ "path": "." }} }}
3. Analyze the output to identify relevant files.
4. {{ "tool": "read_file", "args": {{ "file_path": "important_file.txt" }} }}
5. Summarize the content of the file.
6. GOAL_ACHIEVED: Successfully summarized the file content.
"""
        self.add_to_history("user", prompt)
        plan = self._call_llm(prompt, temperature=0.2)
        self.add_to_history("assistant", plan)
        return plan

class ExecutorAgent(BaseAgent):
    def __init__(self, model: str):
        super().__init__(model, "Executor")
        self.available_tools = {
            "list_directory": tools.list_directory,
            "read_file": tools.read_file,
            "search_file_content": tools.search_file_content,
            "glob": tools.glob,
            "replace_in_file": tools.replace_in_file,
            "write_file": tools.write_file,
            "run_shell_command": tools.run_shell_command,
        }

    def execute_step(self, step_instruction: str) -> str:
        """Executes a single step, which can be a natural language instruction or a tool call."""
        try:
            # Attempt to parse as JSON (tool call)
            step_json = json.loads(step_instruction)
            tool_name = step_json.get("tool")
            tool_args = step_json.get("args", {})

            if tool_name and tool_name in self.available_tools:
                tool_function = self.available_tools[tool_name]
                
                # User confirmation for critical commands
                if tool_name in ["run_shell_command", "write_file", "replace_in_file"]:
                    console.print(f"\n[bold red]AI wants to execute {tool_name} with args: {tool_args}[/bold red]")
                    console.print("[bold red]This command can modify your system. Review carefully.[/bold red]")
                    confirm = Prompt.ask("[bold yellow]Proceed? (yes/no)[/bold yellow]", choices=["yes", "no"], default="no")
                    if confirm.lower() == "no":
                        return json.dumps({"status": "skipped", "message": "Tool execution skipped by user."})
                
                console.print(f"[bold blue]Executing tool: {tool_name} with args: {tool_args}[/bold blue]")
                tool_output = tool_function(**tool_args)
                console.print(f"[bold cyan]Tool Output:[/bold cyan] {tool_output}")
                return tool_output
            else:
                return json.dumps({"error": f"Unknown or unavailable tool: {tool_name}"})
        except json.JSONDecodeError:
            # Not a JSON tool call, treat as natural language instruction
            console.print(f"[bold green]Executor received natural language instruction:[/bold green] {step_instruction}")
            # For natural language instructions, the Executor might just acknowledge or pass it back
            return json.dumps({"status": "natural_language", "message": "Instruction received, no tool executed."})
        except Exception as e:
            return json.dumps({"error": f"Error during execution: {e}"})

class Orchestrator:
    def __init__(self, model: str):
        self.model = model
        self.planner = PlannerAgent(model)
        self.executor = ExecutorAgent(model)
        self.history = []

    def run(self, user_goal: str):
        self.history.append({"role": "user", "content": user_goal})
        console.print(Panel(f"[bold magenta]User Goal:[/bold magenta] {user_goal}", border_style="magenta"))

        current_context_summary = "" # Summarize context for Planner
        iteration_count = 0
        MAX_ITERATIONS = 10 # Prevent infinite loops

        while iteration_count < MAX_ITERATIONS:
            iteration_count += 1
            console.print(Panel(f"[bold blue]Orchestrator: Iteration {iteration_count}/{MAX_ITERATIONS} - Generating Plan...[/bold blue]", border_style="blue"))
            
            # Provide a concise context to the Planner
            plan_response = self.planner.generate_plan(user_goal, current_context_summary)
            console.print(f"[bold yellow]Planner's Plan:[/bold yellow]\n{plan_response}")

            # Parse the plan into individual steps
            steps = [step.strip() for step in plan_response.split('\n') if step.strip()]
            
            if not steps:
                console.print("[bold red]Orchestrator: Planner failed to generate steps. Exiting.[/bold red]")
                break

            all_steps_executed_successfully = True
            step_results = [] # To collect results for context summary

            for step in steps:
                if step.startswith(tuple(str(i) + '.' for i in range(1, 10))): # Check if it's a numbered step
                    step_content = step.split('.', 1)[1].strip()
                else:
                    step_content = step.strip()

                console.print(Panel(f"[bold green]Orchestrator: Executing Step:[/bold green] {step_content}", border_style="green"))
                execution_result = self.executor.execute_step(step_content)
                step_results.append(f"Step '{step_content}' result: {execution_result}")
                
                result_json = {}
                try:
                    result_json = json.loads(execution_result)
                except json.JSONDecodeError:
                    pass # Not a JSON result

                if "error" in result_json or ("status" in result_json and result_json["status"] == "skipped"):
                    console.print("[bold red]Orchestrator: Step execution failed or skipped. Re-planning...[/bold red]")
                    all_steps_executed_successfully = False
                    break # Break from current plan execution to replan

            # Summarize results for the next planning iteration
            current_context_summary = f"Previous plan execution results:\n" + "\n".join(step_results)
            
            if all_steps_executed_successfully:
                console.print(Panel("[bold green]Orchestrator: All steps executed. Checking if goal achieved...[/bold green]", border_style="green"))
                
                # Ask Planner to confirm goal achievement
                final_check_prompt = f"Based on the execution of the plan and the following results:\n{current_context_summary}\nIs the user's goal '{user_goal}' achieved? If yes, respond with 'GOAL_ACHIEVED: [Summary of achievement]'. If not, explain why and suggest the next logical steps to achieve the goal."
                final_response = self.planner._call_llm(final_check_prompt, temperature=0.0)
                
                if final_response.upper().startswith("GOAL_ACHIEVED"):
                    console.print(Panel("[bold green]Orchestrator: Goal achieved![/bold green]", border_style="green"))
                    console.print(f"[bold green]Final Summary:[/bold green] {final_response.replace('GOAL_ACHIEVED:', '').strip()}")
                    break
                else:
                    console.print(Panel("[bold yellow]Orchestrator: Goal not yet achieved. Continuing...[/bold yellow]", border_style="yellow"))
                    console.print(f"[bold yellow]Planner's next thoughts:[/bold yellow] {final_response}")
                    # The next iteration of the loop will generate a new plan based on updated context
            else:
                # If not all steps were executed successfully, the context summary will guide replanning
                console.print(Panel("[bold yellow]Orchestrator: Re-planning due to failed/skipped steps.[/bold yellow]", border_style="yellow"))
        
        if iteration_count >= MAX_ITERATIONS:
            console.print("[bold red]Orchestrator: Max iterations reached. Exiting to prevent infinite loop.[/bold red]")

# --- Main Execution ---

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')

def print_welcome():
    title = "# Cosmic Osmo Autonomous Agent"
    console.print(Markdown(title))
    console.print("Your sophisticated AI assistant for autonomous computer interaction!")

def choose_ollama_model():
    model_name = Prompt.ask("[bold blue]Enter the Ollama model name you want to use (e.g., llama3.1:latest, llama2)[/bold blue]", default="llama3.1:latest")
    return model_name

if __name__ == "__main__":
    clear_screen()
    print_welcome()
    
    ollama_model = choose_ollama_model()
    
    console.print("\n[bold blue]Listing available Ollama models:[/bold blue]")
    # Use a direct subprocess call here as tools.run_shell_command relies on PROJECT_ROOT which is set later
    try:
        import subprocess
        list_output = subprocess.run("ollama list", shell=True, capture_output=True, text=True, check=True)
        console.print(f"STDOUT:\n{list_output.stdout}\nSTDERR:\n{list_output.stderr}")
    except Exception as e:
        console.print(f"[bold red]Error listing Ollama models: {e}[/bold red]")
    console.print("\n")
    
    user_goal = Prompt.ask("[bold yellow]What is your high-level goal for the AI assistant?[/bold yellow]")
    
    orchestrator = Orchestrator(ollama_model)
    orchestrator.run(user_goal)
    
    console.print("\n[bold green]Agent session ended. May your digital journey be productive![/bold green]")
