# Document-based Q&A
import time
import re
import streamlit as st
import pandas as pd
from frontend.i18n import t
from server.stores.chat_store import get_chat_memory
from llama_index.core.llms import ChatMessage, MessageRole
from server.engine import create_query_engine
from server.stores.config_store import CONFIG_STORE


def perform_query(prompt):
    if not st.session_state.query_engine:
        print("Index is not initialized yet")
    if (not prompt) or prompt.strip() == "":
        print("Query text is required")
    try:
        query_response = st.session_state.query_engine.query(prompt)
        return query_response
    except Exception as e:
        print(f"An error occurred while processing the query: {type(e).__name__}: {e}")


def simple_format_response_and_sources(response):
    primary_response = getattr(response, 'response', '')
    output = {"response": primary_response}
    sources = []
    if hasattr(response, 'source_nodes'):
        for node in response.source_nodes:
            node_data = getattr(node, 'node', None)
            if node_data:
                metadata = getattr(node_data, 'metadata', {})
                text = getattr(node_data, 'text', '')
                text = re.sub(r'\n\n|\n|\u2028', lambda m: {'\n\n': '\u2028', '\n': ' ', '\u2028': '\n\n'}[m.group()], text)
                source_info = {
                    "file": metadata.get('file_name', 'N/A'),
                    "page": metadata.get('page_label', 'N/A'),
                    "text": text
                }
                sources.append(source_info)
    output['sources'] = sources
    return output


def chatbox():

    user = st.session_state.get("auth_user", "guest")
    chat_memory = get_chat_memory(f"user:{user}")

    # Load Q&A history
    messages = chat_memory.get()
    if len(messages) == 0:
        # Initialize Q&A record
        chat_memory.put(ChatMessage(role=MessageRole.ASSISTANT, content=t("query.welcome")))
        messages = chat_memory.get()

    # Show Q&A records
    for message in messages:
        with st.chat_message(message.role):
            st.write(message.content)

    if prompt := st.chat_input(t("query.input_placeholder")):
        with st.chat_message(MessageRole.USER):
            st.write(prompt)
            chat_memory.put(ChatMessage(role=MessageRole.USER, content=prompt))
        with st.chat_message(MessageRole.ASSISTANT):
            with st.spinner(t("query.thinking")):
                start_time = time.time()
                response = perform_query(prompt)
                end_time = time.time()
                query_time = round(end_time - start_time, 2)
                if response is None:
                    st.write(t("query.no_answer"))
                else:
                    try:
                        response_text = st.write_stream(response.response_gen)
                    except TypeError:
                        st.warning(t("query.streaming_fallback", error="Ollama/LlamaIndex token count issue"))
                        response_text = str(response)
                        st.write(response_text)
                    except Exception as e:
                        st.warning(t("query.streaming_fallback", error=e))
                        response_text = str(response)
                        st.write(response_text)
                    st.write(t("query.took", seconds=query_time))
                    details_title = t("query.found_docs", count=len(response.source_nodes))
                    with st.expander(details_title, expanded=False):
                        source_nodes = []
                        for item in response.source_nodes:
                            node = item.node
                            score = item.score
                            title = node.metadata.get('file_name', None)
                            if title is None:
                                title = node.metadata.get('title', 'N/A')
                                continue
                            page_label = node.metadata.get('page_label', 'N/A')
                            text = node.text
                            short_text = text[:50] + "..." if len(text) > 50 else text
                            source_nodes.append({
                                t("query.col_title"): title,
                                t("query.col_page"): page_label,
                                t("query.col_text"): short_text,
                                t("query.col_score"): f"{score:.2f}",
                            })
                        df = pd.DataFrame(source_nodes)
                        st.table(df)
                    # store the answer in the chat history
                    chat_memory.put(ChatMessage(role=MessageRole.ASSISTANT, content=response_text))


def main():
    st.header(t("query.title"))
    if st.session_state.llm is not None:
        current_llm_info = CONFIG_STORE.get(key="current_llm_info")
        current_llm_settings = CONFIG_STORE.get(key="current_llm_settings")
        st.caption(t("query.caption",
                     provider=current_llm_info["service_provider"],
                     model=current_llm_info["model"],
                     mode=current_llm_settings["response_mode"],
                     top_k=current_llm_settings["top_k"],
                     temperature=current_llm_settings["temperature"],
                     rerank=current_llm_settings["use_reranker"],
                     top_n=current_llm_settings["top_n"],
                     reranker=current_llm_settings["reranker_model"]))
        if st.session_state.index_manager is not None:
            if st.session_state.index_manager.check_index_exists():
                st.session_state.index_manager.load_index()
                st.session_state.query_engine = create_query_engine(
                    index=st.session_state.index_manager.index,
                    use_reranker=current_llm_settings["use_reranker"],
                    response_mode=current_llm_settings["response_mode"],
                    top_k=current_llm_settings["top_k"],
                    top_n=current_llm_settings["top_n"],
                    reranker=current_llm_settings["reranker_model"])
                print("Index loaded and query engine created")
                chatbox()
            else:
                print("Index does not exist yet")
                st.warning(t("query.empty_kb"))
        else:
            print("IndexManager is not initialized yet.")
            st.warning(t("query.upload_first"))
    else:
        st.warning(t("query.configure_llm"))


main()
