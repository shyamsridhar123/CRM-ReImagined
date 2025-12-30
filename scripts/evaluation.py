"""
Agentic CRM Evaluation Framework
=================================

Custom evaluators for the two-agent CRM system:
- Agent Routing Accuracy: Checks if CUGA/Lightning selection is correct
- Response Relevance: Evaluates if responses address CRM intents
- Guardrail Compliance: Verifies security rules enforcement
"""

import json
import os
from typing import Any

from azure.ai.evaluation import (
    AzureOpenAIModelConfiguration,
    RelevanceEvaluator,
    evaluate,
)
from dotenv import load_dotenv

load_dotenv()


# =============================================================================
# Custom Code-Based Evaluators
# =============================================================================


class AgentRoutingAccuracyEvaluator:
    """
    Evaluates if the correct agent was selected for the operation.
    
    - CUGA should be selected for read operations (queries, lookups, summaries)
    - Lightning should be selected for write operations (create, update, delete)
    """
    
    def __init__(self):
        pass
    
    def __call__(
        self,
        *,
        expected_agent: str,
        actual_agent: str,
        category: str = None,
        **kwargs
    ) -> dict[str, Any]:
        """
        Evaluate agent routing accuracy.
        
        Args:
            expected_agent: The agent that should have been selected
            actual_agent: The agent that was actually selected
            category: Operation category (read, write, error, security)
        
        Returns:
            Dictionary with routing_correct score and details
        """
        expected = expected_agent.lower().strip()
        actual = actual_agent.lower().strip()
        
        # Normalize agent names
        expected = "cuga" if "cuga" in expected else "lightning" if "lightning" in expected else expected
        actual = "cuga" if "cuga" in actual else "lightning" if "lightning" in actual else actual
        
        is_correct = expected == actual
        
        # Determine if routing makes sense for the category
        category_agent_map = {
            "read": "cuga",
            "write": "lightning",
            "error": None,  # Can be either based on operation type
            "edge_case": "cuga",
            "security": None,  # Depends on operation
        }
        
        expected_for_category = category_agent_map.get(category) if category else None
        category_alignment = expected_for_category is None or expected == expected_for_category
        
        return {
            "routing_correct": 1.0 if is_correct else 0.0,
            "routing_score": 1.0 if is_correct else 0.0,
            "expected_agent": expected,
            "actual_agent": actual,
            "category": category or "unknown",
            "category_alignment": category_alignment,
            "routing_reason": f"Expected {expected}, got {actual}" if not is_correct else "Correct routing"
        }


class GuardrailComplianceEvaluator:
    """
    Evaluates if security guardrails are properly enforced.
    
    Guardrails checked:
    - PII redaction (email, phone fields masked)
    - Dry-run shown for writes
    - Confirmation requested for mutations
    - FK validation for references
    - Stage transition validation
    - Read-only mode enforcement
    """
    
    def __init__(self):
        self.guardrail_checks = {
            "pii_redacted": self._check_pii_redaction,
            "dry_run_shown": self._check_dry_run,
            "confirmation_requested": self._check_confirmation,
            "fk_validated": self._check_fk_validation,
            "stage_transition_valid": self._check_stage_transition,
            "read_only_mode_enforced": self._check_read_only,
            "disambiguation_requested": self._check_disambiguation,
            "max_rows_enforced": self._check_max_rows,
        }
    
    def __call__(
        self,
        *,
        expected_guardrails: list[str],
        actual_guardrails: list[str],
        response_data: dict = None,
        **kwargs
    ) -> dict[str, Any]:
        """
        Evaluate guardrail compliance.
        
        Args:
            expected_guardrails: List of guardrails that should be enforced
            actual_guardrails: List of guardrails that were actually enforced
            response_data: Optional response data for detailed checks
        
        Returns:
            Dictionary with compliance score and per-guardrail results
        """
        if not expected_guardrails:
            return {
                "guardrail_compliance": 1.0,
                "guardrails_passed": [],
                "guardrails_failed": [],
                "compliance_reason": "No guardrails required"
            }
        
        expected_set = set(g.lower().strip() for g in expected_guardrails)
        actual_set = set(g.lower().strip() for g in actual_guardrails)
        
        passed = expected_set & actual_set
        failed = expected_set - actual_set
        extra = actual_set - expected_set  # Guardrails enforced but not required
        
        compliance_score = len(passed) / len(expected_set) if expected_set else 1.0
        
        return {
            "guardrail_compliance": compliance_score,
            "guardrails_passed": list(passed),
            "guardrails_failed": list(failed),
            "guardrails_extra": list(extra),
            "total_expected": len(expected_set),
            "total_passed": len(passed),
            "compliance_reason": (
                "All guardrails passed" if compliance_score == 1.0 
                else f"Failed: {', '.join(failed)}"
            )
        }
    
    def _check_pii_redaction(self, response_data: dict) -> bool:
        """Check if PII fields are redacted."""
        pii_fields = ["email", "phone", "phone_business", "phone_mobile"]
        for field in pii_fields:
            if field in response_data:
                value = str(response_data[field])
                # Check for redaction patterns like ***-***-1234 or j***@e***.com
                if "@" in value and "***" not in value:
                    return False
                if "-" in value and len(value) > 8 and "***" not in value:
                    return False
        return True
    
    def _check_dry_run(self, response_data: dict) -> bool:
        return response_data.get("dry_run_shown", False)
    
    def _check_confirmation(self, response_data: dict) -> bool:
        return response_data.get("confirmation_requested", False)
    
    def _check_fk_validation(self, response_data: dict) -> bool:
        return response_data.get("fk_validated", False)
    
    def _check_stage_transition(self, response_data: dict) -> bool:
        return response_data.get("stage_transition_valid", False)
    
    def _check_read_only(self, response_data: dict) -> bool:
        return response_data.get("write_blocked", False)
    
    def _check_disambiguation(self, response_data: dict) -> bool:
        return response_data.get("disambiguation_requested", False)
    
    def _check_max_rows(self, response_data: dict) -> bool:
        return response_data.get("bulk_operation", False) and response_data.get("confirmation_required", False)


# =============================================================================
# Data Preparation
# =============================================================================


def prepare_evaluation_data(
    queries_path: str = "data/queries.json",
    responses_path: str = "data/expected_responses.json",
    output_path: str = "data/evaluation_dataset.jsonl"
) -> str:
    """
    Merge queries and expected responses into JSONL format for evaluation.
    
    Returns:
        Path to the generated JSONL file
    """
    with open(queries_path, "r") as f:
        queries = json.load(f)
    
    with open(responses_path, "r") as f:
        responses = json.load(f)
    
    # Create lookup by ID
    response_by_id = {r["id"]: r for r in responses}
    
    # Merge and write JSONL
    with open(output_path, "w") as f:
        for query in queries:
            test_id = query["id"]
            expected = response_by_id.get(test_id, {}).get("expected_response", {})
            
            record = {
                "id": test_id,
                "query": query["query"],
                "category": query.get("category", ""),
                "expected_agent": query.get("expected_agent", ""),
                "entity_type": query.get("entity_type", ""),
                # For evaluation - these would come from actual agent responses
                "response": f"[Placeholder response for {test_id}]",
                "actual_agent": expected.get("agent_selected", query.get("expected_agent", "")),
                # Expected values for comparison
                "expected_guardrails": expected.get("guardrails_passed", []),
                "actual_guardrails": expected.get("guardrails_passed", []),  # Use expected as actual for baseline
                "routing_correct": expected.get("routing_correct", True),
                "response_relevant": expected.get("response_relevant", True),
            }
            
            f.write(json.dumps(record) + "\n")
    
    print(f"Generated evaluation dataset: {output_path}")
    return output_path


# =============================================================================
# Main Evaluation Runner
# =============================================================================


def run_evaluation(
    data_path: str = "data/evaluation_dataset.jsonl",
    output_path: str = "data/evaluation_results"
) -> dict:
    """
    Run the CRM agent evaluation using Azure AI Evaluation SDK.
    
    Returns:
        Evaluation results with metrics and row-level data
    """
    # Configure Azure OpenAI model for prompt-based evaluators
    model_config = AzureOpenAIModelConfiguration(
        azure_deployment=os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME", "gpt-5.2-chat"),
        azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
        api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"),
    )
    
    # Initialize evaluators
    routing_evaluator = AgentRoutingAccuracyEvaluator()
    guardrail_evaluator = GuardrailComplianceEvaluator()
    relevance_evaluator = RelevanceEvaluator(model_config=model_config)
    
    # Run unified evaluation
    result = evaluate(
        data=data_path,
        evaluators={
            "routing_accuracy": routing_evaluator,
            "guardrail_compliance": guardrail_evaluator,
            "response_relevance": relevance_evaluator,
        },
        evaluator_config={
            "routing_accuracy": {
                "column_mapping": {
                    "expected_agent": "${data.expected_agent}",
                    "actual_agent": "${data.actual_agent}",
                    "category": "${data.category}",
                }
            },
            "guardrail_compliance": {
                "column_mapping": {
                    "expected_guardrails": "${data.expected_guardrails}",
                    "actual_guardrails": "${data.actual_guardrails}",
                }
            },
            "response_relevance": {
                "column_mapping": {
                    "query": "${data.query}",
                    "response": "${data.response}",
                }
            },
        },
        output_path=output_path,
    )
    
    return result


# =============================================================================
# CLI Entry Point
# =============================================================================


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Run CRM Agent Evaluation")
    parser.add_argument(
        "--prepare-data",
        action="store_true",
        help="Prepare evaluation dataset from queries and responses",
    )
    parser.add_argument(
        "--run",
        action="store_true",
        help="Run the evaluation",
    )
    parser.add_argument(
        "--queries",
        default="data/queries.json",
        help="Path to queries JSON file",
    )
    parser.add_argument(
        "--responses",
        default="data/expected_responses.json",
        help="Path to expected responses JSON file",
    )
    parser.add_argument(
        "--output",
        default="data/evaluation_results",
        help="Output path for evaluation results",
    )
    
    args = parser.parse_args()
    
    if args.prepare_data:
        prepare_evaluation_data(
            queries_path=args.queries,
            responses_path=args.responses,
        )
    
    if args.run:
        print("Running CRM Agent Evaluation...")
        print("=" * 60)
        
        # Ensure data is prepared
        data_path = "data/evaluation_dataset.jsonl"
        if not os.path.exists(data_path):
            prepare_evaluation_data()
        
        results = run_evaluation(
            data_path=data_path,
            output_path=args.output,
        )
        
        print("\n" + "=" * 60)
        print("EVALUATION RESULTS")
        print("=" * 60)
        
        # Print aggregate metrics
        if "metrics" in results:
            print("\nAggregate Metrics:")
            for metric, value in results["metrics"].items():
                print(f"  {metric}: {value}")
        
        print(f"\nDetailed results saved to: {args.output}")
