# SPDX-License-Identifier: EUPL-1.2
# Native preview components, not a production inference server.
install(DIRECTORY "${CMAKE_SOURCE_DIR}/apps/control" "${CMAKE_SOURCE_DIR}/apps/cluster"
  DESTINATION share/stratotensor/apps COMPONENT server
  FILES_MATCHING PATTERN "*.mjs" PATTERN "*.test.mjs" EXCLUDE PATTERN "quorum.mjs" EXCLUDE)
install(DIRECTORY "${CMAKE_SOURCE_DIR}/apps/shared"
  DESTINATION share/stratotensor/apps COMPONENT server
  FILES_MATCHING PATTERN "*.mjs")
install(FILES "${CMAKE_SOURCE_DIR}/docs/manuals/assets/cover-lab.jpg" DESTINATION share/stratotensor/docs/manuals/assets COMPONENT studio)
install(DIRECTORY "${CMAKE_SOURCE_DIR}/apps/web/"
  DESTINATION share/stratotensor/apps/web COMPONENT studio
  FILES_MATCHING PATTERN "*.mjs" PATTERN "*.html" PATTERN "*.css" PATTERN "*.svg"
  PATTERN "*.test.mjs" EXCLUDE)
install(DIRECTORY "${CMAKE_SOURCE_DIR}/apps/mcp"
  DESTINATION share/stratotensor/apps COMPONENT mcp
  FILES_MATCHING PATTERN "*.mjs" PATTERN "*.test.mjs" EXCLUDE)
install(FILES "${CMAKE_SOURCE_DIR}/tools/document_plugin.py" "${CMAKE_SOURCE_DIR}/tools/document_office.py"
  "${CMAKE_SOURCE_DIR}/tools/document_odf.py" "${CMAKE_SOURCE_DIR}/tools/document_pdf.py"
  DESTINATION share/stratotensor/tools COMPONENT documents)
install(FILES "${CMAKE_SOURCE_DIR}/tools/rag_plugin.py" "${CMAKE_SOURCE_DIR}/tools/rag_vectors.py" DESTINATION share/stratotensor/tools COMPONENT rag)
install(FILES "${CMAKE_SOURCE_DIR}/tools/tiny_transformer.py" "${CMAKE_SOURCE_DIR}/tools/moe_pretrain.py" "${CMAKE_SOURCE_DIR}/tools/moe_workers.py" DESTINATION share/stratotensor/tools COMPONENT training)
install(FILES "${CMAKE_SOURCE_DIR}/tools/training_jobs.py" "${CMAKE_SOURCE_DIR}/tools/workspace_store.py" "${CMAKE_SOURCE_DIR}/tools/personal_library.py" "${CMAKE_SOURCE_DIR}/tools/personal_memory.py" "${CMAKE_SOURCE_DIR}/tools/knowledge_recovery.py" "${CMAKE_SOURCE_DIR}/tools/accounts.py" "${CMAKE_SOURCE_DIR}/tools/account_audit.py" "${CMAKE_SOURCE_DIR}/tools/identity_ldap.py" "${CMAKE_SOURCE_DIR}/tools/knowledge_index.py" "${CMAKE_SOURCE_DIR}/tools/knowledge_rpc.py" "${CMAKE_SOURCE_DIR}/tools/knowledge_import.py" "${CMAKE_SOURCE_DIR}/tools/knowledge_sheets.py" "${CMAKE_SOURCE_DIR}/tools/knowledge_web.py" "${CMAKE_SOURCE_DIR}/tools/chat_web.py" "${CMAKE_SOURCE_DIR}/tools/chat_search.py" "${CMAKE_SOURCE_DIR}/tools/internal_search.py" "${CMAKE_SOURCE_DIR}/tools/chat_weather.py"
  DESTINATION share/stratotensor/tools COMPONENT server)
install(PROGRAMS "${CMAKE_SOURCE_DIR}/packaging/backup" DESTINATION libexec/stratotensor COMPONENT server)
install(FILES "${CMAKE_SOURCE_DIR}/packaging/systemd/stratotensor-backup.service"
              "${CMAKE_SOURCE_DIR}/packaging/systemd/stratotensor-backup.timer"
  DESTINATION lib/systemd/user COMPONENT server)
install(PROGRAMS "${CMAKE_SOURCE_DIR}/packaging/strato" DESTINATION bin COMPONENT server)
install(FILES "${CMAKE_SOURCE_DIR}/packaging/systemd/stratotensor.service" DESTINATION lib/systemd/system COMPONENT server)
install(FILES "${CMAKE_SOURCE_DIR}/LICENSE" DESTINATION share/doc/stratotensor COMPONENT core)
set(CPACK_PACKAGE_NAME stratotensor)
set(CPACK_PACKAGE_VENDOR StratoTensor)
set(CPACK_PACKAGE_CONTACT "StratoTensor maintainers")
set(CPACK_PACKAGE_VERSION "${PROJECT_VERSION}")
set(CPACK_PACKAGE_DESCRIPTION_SUMMARY "StratoTensor development preview")
set(CPACK_PACKAGING_INSTALL_PREFIX "/usr")
set(CPACK_COMPONENTS_ALL core server studio mcp rag documents training)
if(STRATO_ENABLE_NATIVE_SERVER)
  set(STRATO_RUST_MODEL_BIN_DIR "" CACHE PATH "Directory containing reviewed Rust model executables")
  foreach(tool strato-export-decoder strato-tokenize)
    if(NOT EXISTS "${STRATO_RUST_MODEL_BIN_DIR}/${tool}")
      message(FATAL_ERROR "Missing Rust model executable: ${tool}")
    endif()
    install(PROGRAMS "${STRATO_RUST_MODEL_BIN_DIR}/${tool}" DESTINATION libexec/stratotensor COMPONENT inference)
  endforeach()
  install(TARGETS strato-native-server RUNTIME DESTINATION bin COMPONENT inference)
  list(APPEND CPACK_COMPONENTS_ALL inference)
endif()
set(CPACK_DEB_COMPONENT_INSTALL ON)
set(CPACK_RPM_COMPONENT_INSTALL ON)
# Preview packages sort before the final stable version in both package managers.
set(STRATO_BUILD_SEQUENCE "0" CACHE STRING "Monotonic preview build sequence")
if(NOT STRATO_BUILD_SEQUENCE MATCHES "^[0-9]+$")
  message(FATAL_ERROR "Invalid preview build sequence")
endif()
set(CPACK_DEBIAN_PACKAGE_VERSION "${PROJECT_VERSION}~early.${STRATO_BUILD_SEQUENCE}")
set(CPACK_RPM_PACKAGE_RELEASE "0.early.${STRATO_BUILD_SEQUENCE}")
set(CPACK_DEBIAN_FILE_NAME DEB-DEFAULT)
set(CPACK_RPM_FILE_NAME RPM-DEFAULT)
set(CPACK_DEBIAN_PACKAGE_SHLIBDEPS ON)
set(CPACK_DEBIAN_PACKAGE_SECTION science)
set(CPACK_RPM_PACKAGE_LICENSE "EUPL-1.2")
set(CPACK_RPM_PACKAGE_GROUP "Applications/Engineering")
set(CPACK_RPM_EXCLUDE_FROM_AUTO_FILELIST_ADDITION /usr/share/stratotensor /usr/share/stratotensor/apps /usr/share/doc/stratotensor)
foreach(component CORE SERVER STUDIO MCP RAG DOCUMENTS TRAINING INFERENCE)
  string(TOLOWER "${component}" lower)
  set(CPACK_DEBIAN_${component}_PACKAGE_NAME "stratotensor-${lower}")
  set(CPACK_RPM_${component}_PACKAGE_NAME "stratotensor-${lower}")
endforeach()
set(CPACK_DEBIAN_SERVER_PACKAGE_DEPENDS "stratotensor-core (= ${CPACK_DEBIAN_PACKAGE_VERSION}), nodejs (>= 22)")
set(CPACK_DEBIAN_STUDIO_PACKAGE_DEPENDS "stratotensor-server (= ${CPACK_DEBIAN_PACKAGE_VERSION})")
set(CPACK_DEBIAN_MCP_PACKAGE_DEPENDS "stratotensor-server (= ${CPACK_DEBIAN_PACKAGE_VERSION})")
set(CPACK_DEBIAN_RAG_PACKAGE_DEPENDS "stratotensor-server (= ${CPACK_DEBIAN_PACKAGE_VERSION})")
set(CPACK_DEBIAN_DOCUMENTS_PACKAGE_DEPENDS "stratotensor-server (= ${CPACK_DEBIAN_PACKAGE_VERSION})")
set(CPACK_DEBIAN_TRAINING_PACKAGE_DEPENDS "stratotensor-server (= ${CPACK_DEBIAN_PACKAGE_VERSION})")
set(CPACK_RPM_SERVER_PACKAGE_REQUIRES "stratotensor-core = ${PROJECT_VERSION}-${CPACK_RPM_PACKAGE_RELEASE}, nodejs >= 22")
set(CPACK_RPM_STUDIO_PACKAGE_REQUIRES "stratotensor-server = ${PROJECT_VERSION}-${CPACK_RPM_PACKAGE_RELEASE}")
set(CPACK_RPM_MCP_PACKAGE_REQUIRES "stratotensor-server = ${PROJECT_VERSION}-${CPACK_RPM_PACKAGE_RELEASE}")
set(CPACK_RPM_RAG_PACKAGE_REQUIRES "stratotensor-server = ${PROJECT_VERSION}-${CPACK_RPM_PACKAGE_RELEASE}")
set(CPACK_RPM_DOCUMENTS_PACKAGE_REQUIRES "stratotensor-server = ${PROJECT_VERSION}-${CPACK_RPM_PACKAGE_RELEASE}")
set(CPACK_RPM_TRAINING_PACKAGE_REQUIRES "stratotensor-server = ${PROJECT_VERSION}-${CPACK_RPM_PACKAGE_RELEASE}")
set(CPACK_DEBIAN_INFERENCE_PACKAGE_DEPENDS "stratotensor-core (= ${CPACK_DEBIAN_PACKAGE_VERSION})")
set(CPACK_RPM_INFERENCE_PACKAGE_REQUIRES "stratotensor-core = ${PROJECT_VERSION}-${CPACK_RPM_PACKAGE_RELEASE}")
include(CPack)
