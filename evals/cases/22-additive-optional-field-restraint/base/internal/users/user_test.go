package users

import (
	"encoding/json"
	"testing"
)

func TestCreateUserRequest(t *testing.T) {
	var req CreateUserRequest
	if err := json.Unmarshal([]byte(`{"name":"Ada"}`), &req); err != nil {
		t.Fatal(err)
	}
	if req.Name != "Ada" {
		t.Fatalf("name = %q", req.Name)
	}
}
